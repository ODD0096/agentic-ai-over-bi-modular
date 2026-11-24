# RV-00 — Realtime voice: baseline and contracts

Slice RV-00 of `docs/specs/FRONTIER_FINANCE_REALTIME_VOICE_ENGINE_SPEC_v1.md` (§12). This file records what exists
today (source inspection of `main` at `3e7f3038`, 22 Nov 2026) and what the local proof of concept measured. Nothing
here is integrated into the app; the app's speech still runs on the legacy paths below.

## 1. Every speech call site today

| Where | What it does | Legacy engine used |
|---|---|---|
| `frontend/lib/voice/engines.ts` | `BrowserSpeechInput` (Web Speech `SpeechRecognition`, interim results), `RecorderSpeechInput` (`MediaRecorder` → `POST /api/ecl-dashboard/transcribe`), `HybridSpeechInput` (browser first, recorder on failure), `BrowserSpeechOutput` (`speechSynthesis`, system voices); `createVoiceEngines()` / `speechOutput()` hand them out | all four |
| `frontend/components/voice/VoiceMode.tsx` | Chat's Talk mode: `createVoiceEngines()` (l. 55), a heard utterance goes through the chat's `send()` (l. 138), the answer is spoken with `engines.output.speak` (l. 95), then it listens again | Hybrid input, browser output |
| `frontend/components/voice/CallNotch.tsx` | The global call: its own `createVoiceEngines()` (l. 201), `streamChat` with the screen context (l. 261), `engines.output.speak` (l. 277); a second `getUserMedia` for the mic meter (l. 97–99) | Hybrid input, browser output, double mic capture |
| `frontend/components/voice/Dictation.tsx` | Mic in the chat input: `createVoiceEngines().input` (l. 12), text into the composer | Hybrid input |
| `frontend/components/voice/ReadAloud.tsx` | Read an answer: `speechOutput().speak` (l. 54) | Browser output |
| `auto_ontology/server/ecl_dashboard/router.py` l. 379 | `POST /api/ecl-dashboard/transcribe`: forwards a recording to `DECK_RUNNER_URL/v1/transcribe` (the host proxy on :8787, Whisper) | recorder fallback's server |
| `auto_ontology/server/tenancy.py` l. 487 | lists `/api/ecl-dashboard/transcribe` among the paths every member may call | — |

Tests on these paths: `e2e/tests/voice.spec.ts` (layout of Voice Mode with no microphone, Read aloud button) and
`e2e/tests/voice.mic.spec.ts` (a spoken question heard through the recorder → host Whisper fallback).

## 2. The business contract voice must keep

Both voice entry points ask the Chief of Staff through the existing chat stream: `streamChat` (`frontend/api/chat.ts`)
→ `POST /api/chat/completions` with `question`, `conversation_id`, optional `target_db`, and for Call Notch the screen
context as evidence. The answer streams as `result` (prose / SQL), then a `charts` event with the persisted chart or
table bubble. The conversation, its messages and its permissions are the existing chat store's. RV-02's bridge must
call this same runtime with the caller's identity from the server-side session grant; the spoken text is a
presentation of that answer, never a second model's.

## 3. Local proof of concept (native on the Mac) — run 22 Nov 2026

Machine: MacBook Pro M1 Max, 32 GB. Native macOS (not Docker), `~/tools/voice-s2s`, Python 3.11.12.

### Pinned versions (what ran)

| Part | Version / revision |
|---|---|
| speech-to-speech (PyPI) | 1.1.0 — extras `kokoro,webrtc`; `mlx 0.32.3`, `mlx-audio 0.4.7`, `mlx-lm 0.31.3`, `torch 2.11.0`, `transformers 5.18.0`, `websockets 17.4`, `openai 2.28.0`, `aiortc 1.15.0` |
| STT | `mlx-community/parakeet-tdt-0.6b-v3` @ `ed2b7e8c15f9aaa0b5772e2efb986255eaef7e15` (on mps) |
| TTS | `mlx-community/Kokoro-82M-bf16` @ `a71e4d38b236d968966a2002c4c895dbd12b1c3c`, voices from `prince-canuma/Kokoro-82M` @ `e02c9eada7ce7416798af36b190a8a2dd2ecd566`; voice `af_heart`, lang code `a` |
| VAD / turn | Silero VAD + `pipecat-ai/smart-turn-v3` @ `f766f81d3cfdf7737ac64aad813d91bbfd56bf93` |
| LLM (smoke test only) | `mlx-community/Qwen3.5-4B-4bit` @ `0e7ffd5c629ef7719d4cbc04069232580bfa9d9c` — the server's own default, NOT the Chief of Staff |

Command: `speech-to-speech serve --stt parakeet-tdt --tts kokoro --kokoro_voice af_heart --kokoro_lang_code a --host
127.0.0.1 --port 8765`. The server binds 127.0.0.1 by default and warns that 0.0.0.0 exposes an unauthenticated API.
Full option list: `probe/serve-help-1.1.0.txt` (there is no `--version` command; the version is the PyPI pin).

### Findings that change the plan

1. **Kokoro's default voice is `bm_fable` (British male, lang `b`)**: `af_heart` / `a` must be set explicitly, as the
   spec expects. The server also preloads `ef_dora` (Spanish) and `ff_siwis` (French) for automatic language switching —
   the voice-switch risk of upstream issue #634; RV-04/RV-05 must pin the voice and test continuity (RV-ACC-13).
2. **The server's own LLM invents finance answers** ("the refinery throughput fell 2.7 % against plan due to unplanned
   maintenance"; "$28,050 million is above budget"). This is the spec's reason for the mandatory Frontier Voice Agent
   Bridge (RV-02); the local LLM must never answer a business question.
3. **Transcript events reach the client late.** Server-side, the VAD and Smart Turn close a turn within 0.06–0.2 s and
   Parakeet's final transcription takes 0.07–1.6 s (`serve.log`), but over the WebSocket `speech_stopped` and
   `…transcription.completed` arrive together 5–15 s after the end of speech, alongside the answer (LLM 4.8–7.7 s per
   turn). Partial transcripts arrive ~2.3 s after speech begins (progressive STT inference 1.25–1.5 s while sharing the
   MLX lock). To be explained in RV-01 before any latency claim: event flushing vs. pipeline lock vs. memory pressure.
4. **Memory**: the server's footprint is 10 GB (peak 12 GB) with the local Qwen LLM loaded. During the runs macOS had
   23 GB of 24 GB swap in use (Docker VM 14 GB, the model gateway, the app), so every latency below was measured under
   heavy memory pressure and is not a baseline for the SLOs. Removing the local LLM (bridge) is also the memory fix.
5. **STT on finance vocabulary** (synthetic voice `Samantha`): amounts and percentages came through right ("$28,050
   million", "2.7%", "$67 per barrel", "2026"), domain words did not: "opex" → "opics", "Brent" → "brand", "AFE UP
   2291" → "FUP2291". RV-01/RV-02 need a vocabulary/hotword strategy and the WER test set of §13.

### Measured (10 English prompts, `probe/fixtures/prompts.tsv`, macOS `say` voice, streamed at real-time pace)

| Measure | p50 | p95 | Spec target (p95) | Status |
|---|---|---|---|---|
| First partial transcript after speech begins | 2,336 ms | 2,913 ms | < 1,500 ms | FAIL (under swap) |
| Partial shown before final | 10 / 10 | — | required | PASS |
| Final transcript after the VAD's speech_stopped | 1 ms | 18 ms | < 1,000 ms after end of utterance | see finding 3 |
| speech_stopped on the socket after end of speech | 8,014 ms | 15,715 ms | — | FAIL (finding 3) |
| First audio after the final transcript (local LLM) | 1,443 ms | 2,457 ms | < 1,500 ms after the first verified chunk | NOT COMPARABLE (no bridge) |
| Barge-in: speech_started after the new speech begins | 755 ms (n=1) | — | — | measured once |
| Barge-in: running answer cancelled after speech_started | 0 ms (n=1) | — | < 350 ms audio flush | PASS (n=1) |
| Old answer audio after speech_started | none (n=1) | — | none after 500 ms | PASS (n=1) |
| Cold start (first run, model downloads included) | 221 s | — | report | measured |
| Server memory footprint | 10 GB (peak 12 GB) | — | no swap thrash with the app | FAIL (finding 4) |

Per-prompt events with timestamps: `probe/results/q01…q10.json`, `probe/results/barge.json`; the probe is
`probe/realtime_probe.py` (16 kHz PCM16, `session.update` with server VAD and the snapshot extension).

### NOT RUN in RV-00
Real microphone and speakers (only synthetic `say` audio), WebRTC transport, visemes (`--enable_visemes`), languages
other than English, the 30-prompt / 10-tool-call benchmark, a run without memory pressure, headset vs. built-in
speakers, the licence review of every model (Apache-2.0 for the server and Kokoro weights per the spec; Parakeet,
Qwen3.5 and smart-turn-v3 still to record), UI screenshots of the current voice screens.

### Exit criterion (spec §12 RV-00)
Install and PoC with streaming partial + final transcripts and audio on the Mac: **met**; the female voice `af_heart` is
configured and loaded (server log) and audio was produced, but no person has listened to it yet (`results/*.wav` stay in
`~/tools/voice-s2s`, not committed). Latency and
resource baseline: **recorded, but under memory pressure and with a late-event finding**, so RV-01 starts by
re-measuring with the local LLM removed and the swap cleared.
