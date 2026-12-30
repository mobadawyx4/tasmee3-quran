"""Audio preprocessing before Golden Quran Tasmee Engine.

Applies:
1. First-order 90 Hz high-pass filter (removes DC offset & 50/60/80 Hz fan/AC rumble).
2. Per-device calibrated `mic_gain` multiplier + gentle RMS floor boost for quiet mics.
3. Safe `tanh` soft-clipping so loud peaks never hard-clip.
"""

from __future__ import annotations

import math

import numpy as np


def preprocess_pcm(
    audio: np.ndarray,
    *,
    sample_rate: int = 16_000,
    mic_gain: float = 1.0,
    hpf_hz: float = 90.0,
) -> np.ndarray:
    """Preprocess 16 kHz mono float32 PCM before feeding to Golden Engine."""
    if audio.ndim != 1:
        audio = audio.reshape(-1)
    x = np.ascontiguousarray(audio, dtype=np.float32)
    n = len(x)
    if n == 0:
        return x

    # 1. First-order high-pass filter (80-100 Hz; default 90 Hz)
    # y[i] = alpha * (y[i-1] + x[i] - x[i-1])
    if hpf_hz > 0.0 and sample_rate > 0:
        rc = 1.0 / (2.0 * math.pi * float(hpf_hz))
        dt = 1.0 / float(sample_rate)
        alpha = float(rc / (rc + dt))
        y = np.empty(n, dtype=np.float32)
        prev_x = float(x[0])
        prev_y = 0.0
        y[0] = 0.0
        for i in range(1, n):
            cur_x = float(x[i])
            cur_y = alpha * (prev_y + cur_x - prev_x)
            y[i] = cur_y
            prev_x = cur_x
            prev_y = cur_y
        x = y

    # 2. Apply calibrated mic_gain + gentle RMS normalization if non-silent
    gain = max(0.25, min(6.0, float(mic_gain)))
    x = x * np.float32(gain)

    rms = float(np.sqrt(np.mean(x * x)))
    # If speech is present (> -50 dB) but still quiet (< -26 dB), gently lift toward -20 dB (0.10)
    if 0.003 < rms < 0.05:
        extra = min(2.5, 0.10 / rms)
        x = x * np.float32(extra)

    # 3. Safe tanh soft-clipping (prevents digital harsh clipping while preserving dynamics)
    peak = float(np.max(np.abs(x)))
    if peak > 0.85:
        x = np.float32(0.95) * np.tanh(x / np.float32(0.95))

    return np.ascontiguousarray(x, dtype=np.float32)
