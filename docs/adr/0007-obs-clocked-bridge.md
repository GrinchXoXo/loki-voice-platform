# 0007 · OBS-clocked bridge between the plugin and the local engine

**Status:** accepted · 29 Nov 2026

## Context
An OBS audio filter runs on OBS's audio thread at OBS's pace. The converted voice arrives from the cloud in bursts,
at the network's pace. Writing it into OBS whenever it arrives either starves OBS (silence, crackle) or piles up
delay. The plugin must stay small C with no network stack of its own.

## Decision
The plugin sends each mic block to the local engine over loopback TCP and gets back **exactly as many samples** in
reply, pulled from the engine's playout buffer (silence until primed). OBS is the clock; the engine absorbs all
jitter. The link carries a token from a file only the local user can read.

## Consequences
- OBS never over- or under-runs; all buffering policy (prime, slack, lag cap, de-click) lives in Python and is unit
  tested, including a simulated coarse Windows timer.
- Asyncio replies must be scheduled on the loop thread (`call_soon_threadsafe`); calling the transport from another
  thread broke the Windows proactor loop.
- One local hop adds ~1 ms. Accepted.

## Rejected
Virtual audio cable (extra install, users pick the wrong device); plugin talking to the cloud directly (TLS, auth
and Opus in C, and the same jitter problem).
