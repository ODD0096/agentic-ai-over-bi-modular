# Voice mode — what we looked at (Nov 2026)

Goal: talk with the agent in the chat; see the agent (our 3D-rendered figures, 2D images) talk with
lip-sync in the left quarter of the screen; see your words transcribed live and its answer appear as it
speaks; move to realtime speech later.

| Option                                                   | Licence              | In the browser, no GPU           | Fits our 2D figures                                                 | Notes                                                                                                                                                                                                               |
| -------------------------------------------------------- | -------------------- | -------------------------------- | ------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Web Speech API** (SpeechRecognition + speechSynthesis) | browser              | yes                              | n/a (engine)                                                        | Interim transcripts; word-boundary events for timing. Chrome/Edge recognise via their cloud service, Safari on device; some embedded (Electron) browsers have no service. No packages. **Used now.**                |
| **met4citizen/TalkingHead** (★1.7k, active)              | MIT                  | yes (WebGL)                      | **no** — needs a rigged GLB with ARKit + Oculus viseme blend shapes | The reference for 3D avatars with lip-sync; would need 3D-modelled versions of our figures.                                                                                                                         |
| **met4citizen/HeadAudio**                                | MIT                  | yes (audio worklet)              | yes (emits visemes)                                                 | Audio-driven, real-time viseme detection from any audio stream — **the lip-sync source for realtime speech** (no text or timestamps needed).                                                                        |
| **met4citizen/HeadTTS**                                  | MIT                  | yes (WebGPU/WASM, Kokoro)        | yes (visemes + phoneme timestamps)                                  | Neural English TTS with accurate visemes; a model download (~80 MB+); English only — not for Arabic.                                                                                                                |
| **wass08/wawa-lipsync**                                  | MIT                  | yes (Web Audio)                  | yes (visemes)                                                       | Simple audio → viseme analyser for an `<audio>` element; same role as HeadAudio, less accurate.                                                                                                                     |
| **Rhubarb Lip Sync**                                     | MIT-style (see repo) | no (CLI, offline)                | yes — made for 2D mouth sprites                                     | Needs recorded audio files; not for live speech.                                                                                                                                                                    |
| **CopilotKit OpenDots** — `CallView.tsx`, `useVoice.ts`  | MIT                  | yes (WebRTC to a realtime model) | n/a                                                                 | Call screen pattern reused: live timer, separate user/agent captions, mute, end, status (listening / thinking / speaking). Its realtime transport (WebRTC + server-side session) is the model for our later engine. |

## What we built

- **Engines** (`lib/voice/engines.ts`): `SpeechInput` / `SpeechOutput` interfaces; browser implementations
  today. Words are timed from boundary events (or an estimated timeline when a voice has none), and the
  mouth shapes per word come from the text (`lib/voice/visemes.ts`).
- **Lip-sync on our own figures** (`components/voice/AgentStage.tsx`, `anchors.ts`): per figure we
  measured eyes and mouth in the 512 px renders; while speaking, a skin-toned patch covers the resting
  smile and a mouth is drawn per viseme (closed, open, wide, round, pucker, lip-on-teeth, tongue) under
  the moustache/beard in the figure's glossy toy style; eyelids blink; the figure breathes, sways, bobs
  with the mouth's openness, leans in while listening and shows a thought bubble while thinking.
- **Voice mode** (`components/voice/VoiceMode.tsx`): the agent in the left 25 % (right in Arabic, top 25 %
  on a phone), live transcript (your words grey until final; the answer word by word as it is spoken),
  timer, mute, captions, end (Esc), tap to interrupt, typing fallback; answers are read without chart
  blocks, with figures in words and in the reader's currency; Arabic is translated, then spoken.
- **Read aloud** (`components/voice/ReadAloud.tsx`) for a message's action row.

## Realtime speech later

Implement one class with both interfaces (e.g. `RealtimeVoice`) and return it from
`createVoiceEngines()`:

1. audio in: `getUserMedia` → WebRTC (or WebSocket) to the realtime model **through our server**, which
   holds the provider key, the conversation and the agent's tools (as OpenDots does);
2. server events → `onPartial` / `onFinal` (your transcript) and `onWord` (the agent's text as it streams);
3. the agent's audio → an `<audio>` element and **HeadAudio** → `onViseme` (real audio-driven lip-sync);
4. barge-in → `cancel()`.
   The figure, the transcript and the controls stay as they are.
