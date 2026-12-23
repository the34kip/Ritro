#!/usr/bin/env python3
"""Ritro Launcher v1.0.21 compile fixes (idempotent). Run from the repo root."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
L = ROOT / "Launcher" / "src"
BS = chr(92)
Q = chr(39)
DQ = chr(34)
NL = chr(10)

# gamecfg.rs: correct char literal for the backslash in file.name().replace(...)
gc = L / "gamecfg.rs"
t = gc.read_text(encoding="utf-8")
good_line = "        let name = file.name().replace(" + Q + BS + BS + Q + ", " + DQ + "/" + DQ + ");"
lines = t.splitlines()
changed = False
for i, line in enumerate(lines):
    if "file.name().replace(" in line and line.strip() != good_line.strip():
        lines[i] = good_line
        changed = True
if changed:
    gc.write_text(NL.join(lines) + NL, encoding="utf-8")
    print("gamecfg fixed")
else:
    print("gamecfg ok")

# voice.rs fixes
v = L / "voice.rs"
t = v.read_text(encoding="utf-8")

old_ws = "        if let Err(e) = ws.get_mut().get_mut().set_nonblocking(true) {"
if old_ws in t:
    new_ws = (
        "        let nonblock_ok = match ws.get_mut() {" + NL
        + "            tungstenite::stream::MaybeTlsStream::Plain(s) => s.set_nonblocking(true).is_ok()," + NL
        + "            tungstenite::stream::MaybeTlsStream::Rustls(s) => s.sock.set_nonblocking(true).is_ok()," + NL
        + "            _ => false," + NL
        + "        };" + NL
        + "        if !nonblock_ok {"
    )
    t = t.replace(old_ws, new_ws, 1)
    t = t.replace(
        "let _ = ev.send(VoiceEvent::Error(format!(\"تنظیم اتصال صوتی ممکن نشد: {}\", e)));",
        "let _ = ev.send(VoiceEvent::Error(\"تنظیم اتصال صوتی ممکن نشد.\".to_string()));",
        1,
    )
    print("voice ws nonblocking fixed")
else:
    print("voice ws already fixed")

if "stop_i16" not in t:
    t = t.replace(
        "        cpal::SampleFormat::I16 => device.build_input_stream(",
        "        cpal::SampleFormat::I16 => {" + NL + "            let stop_i16 = stop.clone();" + NL + "            device.build_input_stream(",
        1,
    )
    t = t.replace(
        "            move |data: &[i16], _| {" + NL + "                if stop.load(Ordering::SeqCst) {",
        "            move |data: &[i16], _| {" + NL + "                if stop_i16.load(Ordering::SeqCst) {",
        1,
    )
    t = t.replace(
        "            None," + NL + "        )," + NL + "        cpal::SampleFormat::U16",
        "            None," + NL + "        )" + NL + "        }" + NL + "        cpal::SampleFormat::U16",
        1,
    )
    t = t.replace(
        "        cpal::SampleFormat::U16 => device.build_input_stream(",
        "        cpal::SampleFormat::U16 => {" + NL + "            let stop_u16 = stop.clone();" + NL + "            device.build_input_stream(",
        1,
    )
    t = t.replace(
        "            move |data: &[u16], _| {" + NL + "                if stop.load(Ordering::SeqCst) {",
        "            move |data: &[u16], _| {" + NL + "                if stop_u16.load(Ordering::SeqCst) {",
        1,
    )
    t = t.replace(
        "            None," + NL + "        )," + NL + "        _ => {",
        "            None," + NL + "        )" + NL + "        }" + NL + "        _ => {",
        1,
    )
    print("voice stop clones fixed")
else:
    print("voice stop clones already fixed")

v.write_text(t, encoding="utf-8")
print("launcher v1.0.21 fix1 complete")
