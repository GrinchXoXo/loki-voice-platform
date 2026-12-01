# 0008 · Typed voice notes as async jobs on a serverless GPU, billed as their own product

**Status:** accepted · 30 Nov 2026

## Context
Text-to-speech in a cloned voice with a 0.6B model ran at a real-time factor of ~49 on the free ARM VM (a 30 s note
took over an hour). Users accept a short wait for a note, not for a call. The live call path and its billing work
and must not change.

## Decision
Make each note a **job**: the API holds a credit and writes a row; a dispatcher sends a signed job to a Modal GPU
function (L4, scale to zero) that fetches the reference by presigned URL, generates, encodes Ogg/Opus, uploads by
presigned URL and calls back signed. The app gets a push. New tables only; the feature is behind a server flag and
a beta allow-list. Packs are a separate product with their own checkout and refunds.

## Consequences
- GPU cost only while a note is being made; nothing user-facing is kept on Modal.
- The live system is untouched: no shared tables, no shared GPU, no shared code path for charging.
- A cold GPU adds about a minute. The app is built around "we'll notify you".

## Rejected
CPU on the always-free VM (too slow); keeping a GPU warm (pays for idle); generating on the phone (model too big).
