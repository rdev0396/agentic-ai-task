from __future__ import annotations

import wave
from pathlib import Path

import numpy as np


class MusicBedGenerator:
    """Synthesizes a royalty-free upbeat lo-fi/pop stereo WAV music bed."""

    CHORDS = ([220.0, 261.63, 329.63], [174.61, 220.0, 261.63], [261.63, 329.63, 392.0], [196.0, 246.94, 293.66])

    def __init__(self, bpm: float = 112.0, sr: int = 44100) -> None:
        self.beat_sec = 60.0 / bpm
        self.bar_sec = self.beat_sec * 4
        self.sr = sr

    def _pad_and_bass(self, t: np.ndarray, duration_sec: float) -> np.ndarray:
        n, out = len(t), np.zeros(len(t), dtype=np.float32)
        for bar in range(int(np.ceil(duration_sec / self.bar_sec))):
            s, e = int(bar * self.bar_sec * self.sr), min(n, int((bar + 1) * self.bar_sec * self.sr))
            if s >= n:
                break
            lt, chord = t[s:e] - bar * self.bar_sec, self.CHORDS[bar % 4]
            env = np.sin(np.pi * np.clip(lt / self.bar_sec, 0, 1)) ** 0.45
            pad = sum(0.14 * np.sin(2 * np.pi * f * lt) + 0.04 * np.sin(4 * np.pi * f * lt) for f in chord)
            out[s:e] = pad * env + 0.22 * np.sin(np.pi * chord[0] * lt) * np.exp(-lt * 0.8)
        return out

    def _drums_and_arp(self, n: int, duration_sec: float, rng: np.random.Generator) -> np.ndarray:
        out, step = np.zeros(n, dtype=np.float32), self.beat_sec * 0.5
        for b in range(int(np.ceil(duration_sec / self.beat_sec))):
            pos = int(b * self.beat_sec * self.sr)
            if b % 2 == 0 and pos < n:
                kt = np.linspace(0, min(int(0.18 * self.sr), n - pos) / self.sr, min(int(0.18 * self.sr), n - pos), endpoint=False, dtype=np.float32)
                out[pos : pos + len(kt)] += 0.34 * np.sin(2 * np.pi * np.cumsum(135 * np.exp(-kt * 26) + 46) / self.sr) * np.exp(-kt * 16)
            hp = int((b + 0.5) * self.beat_sec * self.sr)
            if hp < n:
                hl = min(int(0.05 * self.sr), n - hp)
                ht = np.linspace(0, hl / self.sr, hl, endpoint=False, dtype=np.float32)
                out[hp : hp + hl] += 0.045 * rng.standard_normal(hl).astype(np.float32) * np.exp(-ht * 55)
        for s in range(int(np.ceil(duration_sec / step))):
            pos, sl = int(s * step * self.sr), min(int(step * 0.9 * self.sr), n - int(s * step * self.sr))
            if sl > 0:
                st = np.linspace(0, sl / self.sr, sl, endpoint=False, dtype=np.float32)
                freq = self.CHORDS[int((s * step) // self.bar_sec) % 4][s % 3] * 2.0
                out[pos : pos + sl] += 0.065 * np.sin(2 * np.pi * freq * st) * np.exp(-st * 7.5)
        return out

    def generate(self, output_path: Path, duration_sec: float = 15.0, seed: int = 7) -> str:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        n = int(duration_sec * self.sr)
        t = np.linspace(0.0, duration_sec, n, endpoint=False, dtype=np.float32)
        mix = self._pad_and_bass(t, duration_sec) + self._drums_and_arp(n, duration_sec, np.random.default_rng(seed))
        fi, fo = min(n, int(0.4 * self.sr)), min(n, int(1.2 * self.sr))
        mix[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
        mix[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)
        norm = np.clip(mix / (float(np.max(np.abs(mix))) or 1.0) * 0.72, -1.0, 1.0)
        stereo = (np.stack([norm, np.roll(norm, int(0.008 * self.sr))], axis=-1) * 32767.0).astype("<i2")
        with wave.open(str(output_path), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(self.sr)
            wf.writeframes(stereo.tobytes())
        return str(output_path)


def generate_music_bed(output_path: Path, duration_sec: float = 15.0, seed: int = 7, sr: int = 44100) -> str:
    return MusicBedGenerator(sr=sr).generate(output_path, duration_sec=duration_sec, seed=seed)
