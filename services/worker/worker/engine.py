"""Conversion engine interface.

Production loads a zero-shot voice-conversion model on the GPU and keeps a per-voice
speaker profile cache (prepared once on the control plane, stored in object storage,
tagged with model + version). That code is not public. `RingModEngine` is a stand-in
with the same contract, so the platform around it can be built, tested and load-tested
without a GPU.
"""

from __future__ import annotations

from typing import Protocol

import numpy as np

from loki_common.framing import SAMPLE_RATE


class Engine(Protocol):
    def warm_up(self) -> None: ...
    def open(self, voice_id: str) -> Stream: ...


class Stream(Protocol):
    def convert(self, pcm: np.ndarray) -> np.ndarray: ...


class RingModEngine:
    """A 'robot voice' ring modulator. Stateless across sessions, phase-continuous within one."""

    def warm_up(self) -> None:
        # A real engine runs one dummy inference here: the first GPU call can take ~15 s,
        # and /health must not report ready until it has happened.
        self.open("warmup").convert(np.zeros(320, dtype=np.float32))

    def open(self, voice_id: str) -> RingModStream:
        carrier = 30.0 + (sum(voice_id.encode()) % 50)  # different 'voice' per id
        return RingModStream(carrier)


class RingModStream:
    def __init__(self, carrier_hz: float):
        self.step = 2 * np.pi * carrier_hz / SAMPLE_RATE
        self.phase = 0.0

    def convert(self, pcm: np.ndarray) -> np.ndarray:
        n = pcm.size
        ph = self.phase + self.step * np.arange(n)
        self.phase = float((ph[-1] + self.step) % (2 * np.pi)) if n else self.phase
        return (pcm * (0.5 + 0.5 * np.sin(ph))).astype(np.float32)
