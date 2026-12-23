//! In-launcher voice chat: microphone capture (cpal), 4-bit IMA ADPCM at 16 kHz mono
//! (about 64 kbps), relayed through the Ritro server's WebSocket voice room so it works
//! from Iran without TeamSpeak or any extra tool.

use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};
use std::collections::VecDeque;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{sync_channel, Receiver, Sender, SyncSender, TrySendError};
use std::sync::{Arc, Mutex};
use std::time::Duration;

pub const SAMPLE_RATE: u32 = 16000;
pub const BLOCK_SAMPLES: usize = 640; // 40 ms

#[derive(Clone, Debug)]
pub enum VoiceEvent {
    Status(String),
    Error(String),
    PeerCount(usize),
}

pub struct VoiceHandle {
    stop: Arc<AtomicBool>,
}

impl VoiceHandle {
    pub fn stop(&self) {
        self.stop.store(true, Ordering::SeqCst);
    }
}

impl Drop for VoiceHandle {
    fn drop(&mut self) {
        self.stop.store(true, Ordering::SeqCst);
    }
}

const INDEX_TABLE: [i32; 8] = [-1, -1, -1, -1, 2, 4, 6, 8];
const STEP_TABLE: [i32; 89] = [
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73,
    80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494,
    544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499,
    2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442,
    11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767,
];

struct AdpcmState {
    pred: i32,
    idx: usize,
}

impl AdpcmState {
    fn new() -> Self {
        AdpcmState { pred: 0, idx: 0 }
    }

    fn encode_sample(&mut self, sample: i16) -> u8 {
        let step = STEP_TABLE[self.idx.min(88)];
        let mut diff = sample as i32 - self.pred;
        let mut code: u8 = 0;
        if diff < 0 {
            code = 8;
            diff = -diff;
        }
        let mut vpdiff = step >> 3;
        if diff >= step {
            code |= 4;
            diff -= step;
            vpdiff += step;
        }
        let step2 = step >> 1;
        if diff >= step2 {
            code |= 2;
            diff -= step2;
            vpdiff += step2;
        }
        let step3 = step >> 2;
        if diff >= step3 {
            code |= 1;
            vpdiff += step3;
        }
        if code & 8 != 0 {
            self.pred -= vpdiff;
        } else {
            self.pred += vpdiff;
        }
        self.pred = self.pred.clamp(-32768, 32767);
        let delta = INDEX_TABLE[(code & 7) as usize];
        let next = self.idx as i32 + delta;
        self.idx = next.clamp(0, 88) as usize;
        code
    }

    fn decode_sample(&mut self, code: u8) -> i16 {
        let step = STEP_TABLE[self.idx.min(88)];
        let mut vpdiff = step >> 3;
        if code & 4 != 0 {
            vpdiff += step;
        }
        if code & 2 != 0 {
            vpdiff += step >> 1;
        }
        if code & 1 != 0 {
            vpdiff += step >> 2;
        }
        if code & 8 != 0 {
            self.pred -= vpdiff;
        } else {
            self.pred += vpdiff;
        }
        self.pred = self.pred.clamp(-32768, 32767);
        let delta = INDEX_TABLE[(code & 7) as usize];
        let next = self.idx as i32 + delta;
        self.idx = next.clamp(0, 88) as usize;
        self.pred as i16
    }
}

fn encode_block(state: &mut AdpcmState, samples: &[i16]) -> Vec<u8> {
    let n = samples.len().min(BLOCK_SAMPLES);
    let mut out = Vec::with_capacity(4 + (BLOCK_SAMPLES / 2));
    out.push((state.pred & 0xff) as u8);
    out.push(((state.pred >> 8) & 0xff) as u8);
    out.push(state.idx as u8);
    out.push(0);
    let mut i = 0usize;
    while i < n {
        let lo = state.encode_sample(samples[i]);
        let hi = if i + 1 < n { state.encode_sample(samples[i + 1]) } else { 0 };
        out.push(lo | (hi << 4));
        i += 2;
    }
    out
}

fn decode_block(bytes: &[u8], out: &mut VecDeque<i16>) {
    if bytes.len() < 5 {
        return;
    }
    let pred = (bytes[0] as i16) | ((bytes[1] as i16) << 8);
    let mut state = AdpcmState {
        pred: pred as i32,
        idx: (bytes[2] as usize).min(88),
    };
    for &b in &bytes[4..] {
        let lo = state.decode_sample(b & 0x0f);
        let hi = state.decode_sample((b >> 4) & 0x0f);
        out.push_back(lo);
        out.push_back(hi);
    }
    while out.len() > (SAMPLE_RATE as usize) * 2 {
        out.pop_front();
    }
}

struct Resampler {
    phase: f64,
    rate_in: f64,
}

impl Resampler {
    fn new(rate_in: u32) -> Self {
        Resampler { phase: 0.0, rate_in: rate_in.max(1) as f64 }
    }

    /// Feed one mono sample; returns 0 or 1 sample at 16 kHz.
    fn push(&mut self, sample: f32) -> Option<i16> {
        self.phase += SAMPLE_RATE as f64;
        if self.phase >= self.rate_in {
            self.phase -= self.rate_in;
            Some((sample.clamp(-1.0, 1.0) * 32767.0) as i16)
        } else {
            None
        }
    }
}

fn spawn_capture(tx_blocks: SyncSender<Vec<i16>>, stop: Arc<AtomicBool>, ev: Sender<VoiceEvent>) {
    let host = cpal::default_host();
    let device = match host.default_input_device() {
        Some(d) => d,
        None => {
            let _ = ev.send(VoiceEvent::Error("میکروفون پیدا نشد.".to_string()));
            return;
        }
    };
    let supported = match device.default_input_config() {
        Ok(c) => c,
        Err(e) => {
            let _ = ev.send(VoiceEvent::Error(format!("تنظیمات میکروفون خوانده نشد: {}", e)));
            return;
        }
    };
    let sample_format = supported.sample_format();
    let config: cpal::StreamConfig = supported.config();
    let rate = config.sample_rate.0;
    let channels = config.channels.max(1) as usize;
    let err_fn = |_err| {};
    let mut resampler = Resampler::new(rate);
    let mut acc: Vec<i16> = Vec::with_capacity(BLOCK_SAMPLES);
    let tx_f32 = tx_blocks.clone();
    let mut feed = move |mono: f32, acc: &mut Vec<i16>| {
        if let Some(s) = resampler.push(mono) {
            acc.push(s);
            if acc.len() >= BLOCK_SAMPLES {
                let block: Vec<i16> = acc.drain(..).collect();
                match tx_blocks.try_send(block) {
                    Ok(()) => {}
                    Err(TrySendError::Full(_)) => {}
                    Err(TrySendError::Disconnected(_)) => {}
                }
            }
        }
    };
    let stream = match sample_format {
        cpal::SampleFormat::F32 => {
            let mut r2 = Resampler::new(rate);
            let mut acc2: Vec<i16> = Vec::with_capacity(BLOCK_SAMPLES);
            let tx2 = tx_f32;
            let stop2 = stop.clone();
            device.build_input_stream(
                &config,
                move |data: &[f32], _| {
                    if stop2.load(Ordering::SeqCst) {
                        return;
                    }
                    for frame in data.chunks(channels) {
                        let mut sum = 0.0f32;
                        for s in frame {
                            sum += *s;
                        }
                        let mono = sum / frame.len() as f32;
                        if let Some(s) = r2.push(mono) {
                            acc2.push(s);
                            if acc2.len() >= BLOCK_SAMPLES {
                                let block: Vec<i16> = acc2.drain(..).collect();
                                let _ = tx2.try_send(block);
                            }
                        }
                    }
                },
                err_fn,
                None,
            )
        }
        cpal::SampleFormat::I16 => {
            let stop_i16 = stop.clone();
            device.build_input_stream(
            &config,
            move |data: &[i16], _| {
                if stop_i16.load(Ordering::SeqCst) {
                    return;
                }
                for frame in data.chunks(channels) {
                    let mut sum = 0.0f32;
                    for s in frame {
                        sum += *s as f32 / 32768.0;
                    }
                    feed(sum / frame.len() as f32, &mut acc);
                }
            },
            err_fn,
            None,
        )
        }
        cpal::SampleFormat::U16 => {
            let stop_u16 = stop.clone();
            device.build_input_stream(
            &config,
            move |data: &[u16], _| {
                if stop_u16.load(Ordering::SeqCst) {
                    return;
                }
                for frame in data.chunks(channels) {
                    let mut sum = 0.0f32;
                    for s in frame {
                        sum += (*s as f32 - 32768.0) / 32768.0;
                    }
                    feed(sum / frame.len() as f32, &mut acc);
                }
            },
            err_fn,
            None,
        )
        }
        _ => {
            let _ = ev.send(VoiceEvent::Error("فرمت میکروفون پشتیبانی نمی‌شود.".to_string()));
            return;
        }
    };
    match stream {
        Ok(s) => {
            if let Err(e) = s.play() {
                let _ = ev.send(VoiceEvent::Error(format!("شروع میکروفون ممکن نشد: {}", e)));
                return;
            }
            while !stop.load(Ordering::SeqCst) {
                std::thread::sleep(Duration::from_millis(120));
            }
            drop(s);
        }
        Err(e) => {
            let _ = ev.send(VoiceEvent::Error(format!("باز کردن میکروفون ممکن نشد: {}", e)));
        }
    }
}

fn spawn_playback(buffer: Arc<Mutex<VecDeque<i16>>>, stop: Arc<AtomicBool>, ev: Sender<VoiceEvent>) {
    let host = cpal::default_host();
    let device = match host.default_output_device() {
        Some(d) => d,
        None => {
            let _ = ev.send(VoiceEvent::Error("بلندگو پیدا نشد.".to_string()));
            return;
        }
    };
    let supported = match device.default_output_config() {
        Ok(c) => c,
        Err(e) => {
            let _ = ev.send(VoiceEvent::Error(format!("تنظیمات بلندگو خوانده نشد: {}", e)));
            return;
        }
    };
    let sample_format = supported.sample_format();
    let config: cpal::StreamConfig = supported.config();
    let rate = config.sample_rate.0.max(1) as f64;
    let channels = config.channels.max(1) as usize;
    let err_fn = |_err| {};
    let next_sample = move |buffer: &Arc<Mutex<VecDeque<i16>>>, pos: &mut f64, last: &mut i16| -> i16 {
        *pos += SAMPLE_RATE as f64;
        while *pos >= rate {
            *pos -= rate;
            if let Ok(mut q) = buffer.lock() {
                if let Some(s) = q.pop_front() {
                    *last = s;
                } else {
                    *last = 0;
                }
            }
        }
        *last
    };
    let buf2 = buffer.clone();
    let stop2 = stop.clone();
    let stream = match sample_format {
        cpal::SampleFormat::F32 => {
            let b = buffer.clone();
            let s2 = stop.clone();
            let mut pos = 0.0f64;
            let mut last = 0i16;
            device.build_output_stream(
                &config,
                move |data: &mut [f32], _| {
                    if s2.load(Ordering::SeqCst) {
                        for v in data.iter_mut() {
                            *v = 0.0;
                        }
                        return;
                    }
                    for frame in data.chunks_mut(channels) {
                        let s = next_sample(&b, &mut pos, &mut last) as f32 / 32768.0;
                        for v in frame.iter_mut() {
                            *v = s;
                        }
                    }
                },
                err_fn,
                None,
            )
        }
        cpal::SampleFormat::I16 => {
            let b = buffer.clone();
            let s2 = stop.clone();
            let mut pos = 0.0f64;
            let mut last = 0i16;
            device.build_output_stream(
                &config,
                move |data: &mut [i16], _| {
                    if s2.load(Ordering::SeqCst) {
                        for v in data.iter_mut() {
                            *v = 0;
                        }
                        return;
                    }
                    for frame in data.chunks_mut(channels) {
                        let s = next_sample(&b, &mut pos, &mut last);
                        for v in frame.iter_mut() {
                            *v = s;
                        }
                    }
                },
                err_fn,
                None,
            )
        }
        cpal::SampleFormat::U16 => {
            let b = buf2.clone();
            let s2 = stop2.clone();
            let mut pos = 0.0f64;
            let mut last = 0i16;
            device.build_output_stream(
                &config,
                move |data: &mut [u16], _| {
                    if s2.load(Ordering::SeqCst) {
                        for v in data.iter_mut() {
                            *v = 32768;
                        }
                        return;
                    }
                    for frame in data.chunks_mut(channels) {
                        let s = (next_sample(&b, &mut pos, &mut last) as i32 + 32768) as u16;
                        for v in frame.iter_mut() {
                            *v = s;
                        }
                    }
                },
                err_fn,
                None,
            )
        }
        _ => {
            let _ = ev.send(VoiceEvent::Error("فرمت بلندگو پشتیبانی نمی‌شود.".to_string()));
            return;
        }
    };
    match stream {
        Ok(s) => {
            let _ = s.play();
            while !stop.load(Ordering::SeqCst) {
                std::thread::sleep(Duration::from_millis(120));
            }
            drop(s);
        }
        Err(e) => {
            let _ = ev.send(VoiceEvent::Error(format!("باز کردن بلندگو ممکن نشد: {}", e)));
        }
    }
}

pub fn start(ws_url: String, ev: Sender<VoiceEvent>) -> VoiceHandle {
    let stop = Arc::new(AtomicBool::new(false));
    let handle_stop = stop.clone();
    std::thread::spawn(move || {
        let _ = ev.send(VoiceEvent::Status("در حال اتصال به اتاق صوتی...".to_string()));
        let (mut ws, _resp) = match tungstenite::connect(ws_url.as_str()) {
            Ok(pair) => pair,
            Err(e) => {
                let _ = ev.send(VoiceEvent::Error(format!("اتصال اتاق صوتی برقرار نشد: {}", e)));
                return;
            }
        };
        let nonblock_ok = match ws.get_mut() {
            tungstenite::stream::MaybeTlsStream::Plain(s) => s.set_nonblocking(true).is_ok(),
            tungstenite::stream::MaybeTlsStream::Rustls(s) => s.sock.set_nonblocking(true).is_ok(),
            _ => false,
        };
        if !nonblock_ok {
            let _ = ev.send(VoiceEvent::Error("تنظیم اتصال صوتی ممکن نشد.".to_string()));
            return;
        }
        let _ = ev.send(VoiceEvent::Status("به اتاق صوتی وصل شدی.".to_string()));

        let (tx_blocks, rx_blocks): (SyncSender<Vec<i16>>, Receiver<Vec<i16>>) = sync_channel(48);
        let play_buffer: Arc<Mutex<VecDeque<i16>>> = Arc::new(Mutex::new(VecDeque::new()));

        {
            let ev_in = ev.clone();
            let stop_in = stop.clone();
            std::thread::spawn(move || spawn_capture(tx_blocks, stop_in, ev_in));
        }
        {
            let ev_out = ev.clone();
            let stop_out = stop.clone();
            let buf_out = play_buffer.clone();
            std::thread::spawn(move || spawn_playback(buf_out, stop_out, ev_out));
        }

        let mut enc_state = AdpcmState::new();
        while !stop.load(Ordering::SeqCst) {
            while let Ok(block) = rx_blocks.try_recv() {
                let frame = encode_block(&mut enc_state, &block);
                if let Err(e) = ws.send(tungstenite::Message::Binary(frame)) {
                    let _ = ev.send(VoiceEvent::Error(format!("ارسال صدا قطع شد: {}", e)));
                    return;
                }
            }
            loop {
                match ws.read() {
                    Ok(tungstenite::Message::Binary(data)) => {
                        if let Ok(mut q) = play_buffer.lock() {
                            decode_block(&data, &mut q);
                        }
                    }
                    Ok(tungstenite::Message::Text(text)) => {
                        if let Ok(v) = serde_json::from_str::<serde_json::Value>(&text) {
                            let kind = v.get("type").and_then(|x| x.as_str()).unwrap_or("");
                            if kind == "joined" || kind == "left" {
                                let m = v.get("members").and_then(|x| x.as_u64()).unwrap_or(0) as usize;
                                let peers = m.saturating_sub(1);
                                let _ = ev.send(VoiceEvent::PeerCount(peers));
                            }
                        }
                    }
                    Ok(tungstenite::Message::Close(_)) => {
                        let _ = ev.send(VoiceEvent::Status("اتاق صوتی بسته شد.".to_string()));
                        return;
                    }
                    Ok(_) => {}
                    Err(tungstenite::Error::Io(ref e))
                        if e.kind() == std::io::ErrorKind::WouldBlock
                            || e.kind() == std::io::ErrorKind::TimedOut => {}
                    Err(tungstenite::Error::ConnectionClosed) | Err(tungstenite::Error::AlreadyClosed) => {
                        let _ = ev.send(VoiceEvent::Status("اتاق صوتی بسته شد.".to_string()));
                        return;
                    }
                    Err(e) => {
                        let _ = ev.send(VoiceEvent::Error(format!("اتصال اتاق صوتی قطع شد: {}", e)));
                        return;
                    }
                }
                break;
            }
            std::thread::sleep(Duration::from_millis(12));
        }
        let _ = ws.close(None);
        let _ = ev.send(VoiceEvent::Status("از اتاق صوتی خارج شدی.".to_string()));
    });
    VoiceHandle { stop: handle_stop }
}
