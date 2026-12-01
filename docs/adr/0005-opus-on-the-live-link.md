# ADR-0005: Opus on the live link

- Status: accepted

## Context
Raw PCM at 16 kHz is 256 kb/s per direction. Mobile networks in the target market are lossy and variable.

## Decision
Clients and worker negotiate `audio_encodings: ["opus"]` at session start; frames are 20 ms Opus at 32 kb/s,
length-prefixed (`uint16 LE`) inside binary WebSocket messages. PCM remains as a fallback (and as the
reference implementation's format).

## Consequences
- 8× less bandwidth; noticeably clearer calls on weak networks.
- Encoder/decoder on every client (libopus on Android, libopus/PyAV on desktop).
- A playout buffer with priming, re-prime after underrun, short fades and a drift governor is needed on the
  receiving side; tuned identically on Android and desktop.
