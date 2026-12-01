# Clients

Loki ships three ways to use the same voices. They share one account system, one ticket format and one ledger,
and they differ in the only place they have to: how audio gets in and out.

<img src="diagrams/clients.svg" alt="Three client lanes: Android app, OBS plugin with local engine, and typed voice notes on a serverless GPU." width="100%">

## Android app (Kotlin, Jetpack Compose)

- **Capture:** 48 kHz mic → 16 kHz with a 63-tap anti-aliased decimator that keeps its phase across blocks
  (plain every-third-sample decimation aliases; dropping partial frames crackles).
- **Link:** Opus over WSS to the GPU worker, with a jitter buffer that primes, re-primes after an underrun, and
  caps lag so a bad network costs a short cut instead of seconds of delay.
- **Output router:** speaker, a voice-note recorder (WhatsApp / Telegram), or a live call. On calls the converted
  audio is injected so the other side hears only the Loki voice; if conversion stops mid-call the injector keeps
  running with silence (**the real mic never leaks**).
- **Billing UX:** server-side minutes, plans and packs; the app never decides what you're charged.

## OBS plugin (C) + local engine (Python)

Streamers don't want a second audio app fighting OBS for the mic, so the plugin is an **audio filter on the mic
source** and the cloud work happens in a small local engine.

- **OBS-clocked bridge** ([ADR-0007](adr/0007-obs-clocked-bridge.md)): for every block OBS gives the filter, the
  engine answers with exactly the same number of samples from its playout buffer. OBS never over- or under-runs,
  whatever the network does. Loopback only, with a per-install token.
- **Mute until live:** the filter outputs silence until converted audio is flowing and whenever the engine is off.
- **Lag cap + de-click:** a fast governor drops quiet chunks when the buffer drifts above target; a hard cap trims
  the oldest audio if it's far behind; joins between worker windows and governor splices are smoothed with a 5 ms
  raised-cosine ramp so they don't pop.
- **Billing:** a session starts only while OBS is actually sending audio and stops within seconds of the filter
  being turned off.
- **Add a voice from the PC:** `loki-engine voice-add` records ~55 s (with a reading script and level meter) or
  converts any audio file to the server's reference contract (mono, 16 kHz, PCM16, 45–60 s), uploads it, and the
  plugin's voice list refreshes on its own.
- **Build:** GitHub Actions builds the Windows plugin; users install from a zip, no Visual Studio needed.

## Typed voice notes (async)

Type a message, get it back as a voice note in your Loki voice, then play it or send it into WhatsApp/Telegram
through the same injection path as recorded notes. It's slow (about a minute) and GPU-heavy, so it's a **job**,
not a stream ([ADR-0008](adr/0008-typed-notes-as-async-jobs.md)).

<img src="diagrams/typed-notes.svg" alt="Sequence: app submits text, API holds a credit and queues the job, dispatcher sends a signed job to the serverless GPU, which fetches the reference, uploads the note and calls back; the user gets a push and is charged on success." width="100%">

- Postgres queue with `SELECT … FOR UPDATE SKIP LOCKED`, a dispatcher service with in-flight limits, timeouts and
  bounded retries.
- Modal serverless GPU (L4 by default, scales to zero); the reference audio and the result move by **presigned
  URLs**, so the GPU holds no storage credentials; job and callback are HMAC-signed.
- Billing is its own product: note packs that expire, or plan minutes at a fixed rate per note. Credits are held
  at submit, charged when the note is ready, released on failure; one free redo per note.
- Ships dark: a server flag plus a beta allow-list decide who sees the feature.

## Admin console (React, Vite, Cloudflare Pages)

One console for every product, split by the `X-Loki-Client` tag ([ADR-0006](adr/0006-client-tagging-for-revenue.md)).
Screenshots below use the console's built-in demo data.

| Overview | Typed notes |
|---|---|
| <img src="screenshots/admin-overview.png" alt="Admin console overview: on-air sessions, GPU status, revenue by product."> | <img src="screenshots/admin-typed-notes.png" alt="Typed notes page: notes made, pack revenue, make time, daily trend, GPU queue."> |
| **GPU workers** | |
| <img src="screenshots/admin-gpu.png" alt="GPU worker status: on-demand start, idle stop, load and health."> | |
