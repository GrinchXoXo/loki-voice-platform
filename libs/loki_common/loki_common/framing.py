"""Audio framing on the live link.

Each binary WebSocket message is one 20 ms frame of mono PCM s16le at 16 kHz (640 bytes)
or an Opus packet in production. The stub engine in this repo uses PCM so it runs anywhere.
"""

SAMPLE_RATE = 16_000
FRAME_MS = 20
FRAME_SAMPLES = SAMPLE_RATE * FRAME_MS // 1000
FRAME_BYTES = FRAME_SAMPLES * 2
