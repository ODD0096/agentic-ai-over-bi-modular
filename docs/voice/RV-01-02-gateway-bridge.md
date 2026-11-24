# RV-01 / RV-02 — Voice gateway, typed client and the Chief of Staff bridge

Slices RV-01 and RV-02 of `docs/specs/FRONTIER_FINANCE_REALTIME_VOICE_ENGINE_SPEC_v1.md`, built together on
`feat/voice-rv01` because the gateway carries the bridge's identity. Nothing in the existing voice UI uses them yet
(that is RV-05); the legacy speech paths still run.

## What was built

| Part | Where | What it does |
|---|---|---|
| Session grants | `auto_ontology/server/voice/grants.py` | HMAC grants from a key derived from `INTERNAL_IDENTITY_SECRET`: a one-use 60 s connect grant (audience `ws`) and a bridge grant (audience `bridge`) bound to tenant, user, conversation and session; one live call per person; capacity = `VOICE_MAX_PARALLEL_LOCAL`; ending a session revokes both |
| Routes | `auto_ontology/server/voice/router.py`, relayed by `frontend/app/api/voice/[[...path]]` | `GET /api/voice/config` (platform defaults: en-US, `kokoro:af_heart`, captions on, engine state), `POST /api/voice/session`, `POST /api/voice/session/{id}/end` |
| Gateway | `auto_ontology/server/voice/gateway.py` (`WS /api/voice/realtime?grant=`) | Checks origin and grant, connects to the speech server (server-side `VOICE_BACKEND_WS_URL`), writes the instructions itself (with the bridge grant), forwards only audio, `response.cancel` and audio-only `session.update`; removes instructions from events to the browser; size/rate limits; ends the session on close |
| Bridge | `auto_ontology/server/voice/bridge.py` (`POST /api/voice/bridge/v1/chat/completions`) | OpenAI-compatible stream for the speech server (`--llm_backend chat-completions`, key `VOICE_BRIDGE_KEY`): reads the grant from system messages only, asks the existing `POST /api/chat/completions` as that user in that conversation, speaks the answer without markup, citations, tables, SQL or its "Checks:" paragraph; fixed sentence when there is no live grant or no answer (fail closed); keep-alive comments every 5 s for the speech server's 20 s read timeout; the speech server's own model is never used |
| Typed client | `frontend/lib/voice/realtime/{types,events,audio,session}.ts` | The spec's `VoiceEvent` / `VoiceSessionController`; a pure normalizer (partial/snapshot/final, interrupted finals, stale audio dropped); one microphone through an AudioWorklet at 16 kHz with its level for the waveform (no second getUserMedia); gapless playback with instant flush; no browser speech fallback |

The identity middleware lists `/api/voice/realtime` and `/api/voice/bridge` as public paths: a browser WebSocket and the
speech server cannot sign; the grant and the bridge key authenticate them instead.

## Verified (22 Nov 2026)

| Check | Result |
|---|---|
| `auto_ontology/server/voice/tests/test_voice.py` (9): grants bound, one-use, expired, forged, revoked, capacity, second call ends the first; bridge refuses without the key, ignores a grant spoken by the user, fails closed, warm-up gets no data; speakable keeps every figure and drops the Checks paragraph; gateway keeps only audio settings and hides the grant | PASS |
| `frontend/lib/voice/realtime/realtime.test.ts` (5): transcript rules, barge-in, mock-provider session (grant, audio, playback, flush, cleanup), engine down → `engine_unavailable` without fallback, busy → recoverable | PASS |
| Live negative checks, `probe/security_probe.py` against the running gateway: forged grant, wrong origin, reused grant, a tool output sent by the browser, the bridge grant reaching the browser, the bridge with a wrong key | 6 / 6 PASS |
| Live end to end as Corvane's CFO (synthetic `say` audio → gateway → speech server → bridge → Chief of Staff → Kokoro `af_heart`), `probe/results-bridge/` | q01 answered with Corvane's figures |
| RV-02 exit — same figures by chat and by voice (q01) | PASS (n=1): 1,482 USD m October, 1,509 USD m September, 27 USD m lower, 1.8 % |
| Speech server memory without its own LLM | 4.1 GB (was 10 GB with Qwen); warm start 23 s |

## Findings

1. **The turn is committed when the first answer text arrives** (speech-to-speech's speculative turns: the person can
   still resume). So `speech_stopped`, the final transcript and `response.created` reach the client together with the
   Chief of Staff's first words — 10–13 s after the end of speech. The rewritable snapshot already holds the right
   text 0.2 s after the end of speech, so the UI shows it at once. Whether to speak a short acknowledgement while the
   Chief of Staff works is an owner decision (not built).
2. **The Chief of Staff asks back with choices** ("Which period … ? October 2026 · Q3 2026 · Year to date 2026 ·
   September 2026"); spoken, the options run together. RV-05 must speak choices as a list and let the person answer.
3. **Latency** (n=3, Docker and the model gateway running): first partial 3.1–4.6 s (one outlier 17.5 s), first
   audio 3.8–7.0 s after the final transcript — the Chief of Staff's own answer time. Not an SLO baseline.

## NOT RUN
The barge-in run through the gateway (interrupted by the end of the build session), conversation persistence (runs
were stateless: no `conversation_id`), the 30-prompt / 10-tool benchmark, a real microphone, WebRTC, the UI (RV-05).
