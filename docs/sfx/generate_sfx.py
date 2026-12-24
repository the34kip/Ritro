#!/usr/bin/env python3
"""Generate Ritro launcher UI sound pack (WAV, mono 44.1 kHz, 16-bit, <=0.5 s).

Self-made synthetic tones (CC0). Run: python generate_sfx.py
Writes sfx_*.wav next to this script.
"""
import math
import os
import wave

import numpy as np

SR = 44100
OUT = os.path.dirname(os.path.abspath(__file__))


def env(t, dur, attack, release):
    return np.clip(t / max(attack, 1e-4), 0, 1) * np.clip((dur - t) / max(release, 1e-4), 0, 1)


def tone(freq, dur, attack, release, decay, harm=((1, 1.0), (2, 0.12), (3, 0.04))):
    n = max(1, int(SR * dur))
    t = np.arange(n) / SR
    s = sum(g * np.sin(2 * np.pi * freq * m * t) for m, g in harm)
    s *= np.exp(-t / decay) * env(t, dur, attack, release)
    return s / max(np.max(np.abs(s)), 1e-9)


def sweep(f0, f1, dur, attack, release, harm=((1, 1.0), (2, 0.08))):
    n = max(1, int(SR * dur))
    t = np.arange(n) / SR
    ph = 2 * np.pi * (f0 * t + (f1 - f0) * t * t / (2 * dur))
    s = sum(g * np.sin(ph * m) for m, g in harm)
    s *= env(t, dur, attack, release)
    return s / max(np.max(np.abs(s)), 1e-9)


def mix(parts, dur):
    n = int(SR * dur)
    out = np.zeros(n)
    for start, sig in parts:
        i = int(start * SR)
        j = min(n, i + len(sig))
        if j > i:
            out[i:j] += sig[:j - i]
    return out


def save(name, sig, peak):
    sig = np.asarray(sig, dtype=np.float64)
    m = np.max(np.abs(sig))
    if m > 0:
        sig = sig * (peak / m)
    f = int(SR * 0.004)
    if len(sig) > 2 * f:
        sig[:f] *= np.linspace(0, 1, f)
        sig[-f:] *= np.linspace(1, 0, f)
    pcm = (np.clip(sig, -1, 1) * 32767).astype(np.int16)
    path = os.path.join(OUT, name)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    db = 20 * math.log10(max(peak, 1e-9))
    print(f"{name}: {len(sig) / SR * 1000:.0f} ms, {db:.1f} dBFS, {os.path.getsize(path)} bytes")


def main():
    rng = np.random.default_rng(11)

    save("sfx_hover.wav", tone(1450, 0.038, 0.002, 0.015, 0.010, ((1, 1), (2, 0.06))), 0.038)

    n = int(SR * 0.06)
    t = np.arange(n) / SR
    noise = rng.normal(0, 1, n) * np.exp(-t / 0.004)
    lp = np.copy(noise)
    for i in range(1, n):
        lp[i] = 0.75 * lp[i - 1] + 0.25 * noise[i]
    lp = lp / max(np.max(np.abs(lp)), 1e-9) * 0.30
    click = tone(540, 0.06, 0.002, 0.012, 0.014, ((1, 1), (2, 0.10))) + lp * 0.35
    save("sfx_click.wav", click, 0.111)

    a = tone(640, 0.055, 0.004, 0.020, 0.030, ((1, 1), (2, 0.08)))
    b = tone(860, 0.075, 0.004, 0.025, 0.035, ((1, 1), (2, 0.08)))
    save("sfx_tab_change.wav", mix([(0.0, a), (0.025, b)], 0.13), 0.10)

    save("sfx_download_start.wav", sweep(392, 587, 0.18, 0.02, 0.04), 0.11)

    a = tone(523.25, 0.10, 0.006, 0.030, 0.050, ((1, 1), (2, 0.08)))
    b = tone(783.99, 0.16, 0.006, 0.050, 0.060, ((1, 1), (2, 0.08)))
    save("sfx_download_end.wav", mix([(0.0, a), (0.09, b)], 0.26), 0.11)

    a = tone(783.99, 0.12, 0.006, 0.040, 0.060, ((1, 1), (2, 0.10)))
    b = tone(1046.5, 0.15, 0.006, 0.050, 0.070, ((1, 1), (2, 0.08)))
    save("sfx_notification.wav", mix([(0.0, a), (0.10, b)], 0.24), 0.13)

    save("sfx_game_launch.wav", sweep(174.6, 261.6, 0.42, 0.09, 0.14, ((1, 1), (2, 0.18), (3, 0.06))), 0.13)

    p1 = tone(196, 0.06, 0.004, 0.020, 0.030, ((1, 1), (2, 0.10), (3, 0.03)))
    p2 = tone(164.8, 0.075, 0.004, 0.025, 0.035, ((1, 1), (2, 0.10), (3, 0.03)))
    save("sfx_error.wav", mix([(0.0, p1), (0.075, p2)], 0.17), 0.12)

    a = tone(698.5, 0.06, 0.003, 0.020, 0.025, ((1, 1), (2, 0.15)))
    b = tone(932.3, 0.14, 0.004, 0.050, 0.060, ((1, 1), (2, 0.12)))
    save("sfx_friend_online.wav", mix([(0.0, a), (0.055, b)], 0.21), 0.11)


if __name__ == "__main__":
    main()
