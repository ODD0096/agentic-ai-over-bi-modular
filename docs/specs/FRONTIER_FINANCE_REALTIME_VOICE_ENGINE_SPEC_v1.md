# Frontier Finance — Realtime Voice Engine V1.0

Status: implementatiespecificatie (PROPOSED; niet gebouwd of getest)
Datum: 22 november 2026
Repository: ayoubse/Agentic-AI-over-BI (main)
Bronbasis: actuele Frontier Finance-bronbestanden en Hugging Face speech-to-speech-documentatie (22 november 2026).
Roadmap: cross-cutting platform feature, gekoppeld aan M9 / Chief of Staff en H4 (human collaboration), zonder M0–M7
finance-correctness en governance te omzeilen.
Beslissing product owner: vervang alle bestaande speech-engines; behoud de UX, bestaande Chief of Staff, bestaande
conversaties en bestaande financiële capabilities. Algemene instellingen + persoonlijke instellingen. Standaard
vrouwelijke Engelstalige stem.

> Stored as delivered by the product owner on 22 Nov 2026 (pasted in the build session). Implementation status per
> slice is kept in `docs/architecture/IMPLEMENTATION_LEDGER.md`, never in this file.

Definitie van 'vervangen': alle voice-uitvoeringspaden voor Voice Mode, Call Notch, Dictation en Read Aloud gebruiken
voortaan dezelfde nieuwe realtime service. Bestaande React UI-elementen, avatars, lip-sync-assets en teksttransformaties
worden behouden waar bruikbaar. Legacy browser/recorder speech-implementaties worden pas verwijderd ná gemeten pariteit,
data-migratie en geslaagde regressietests. Geen blijvende parallelle 'fallback stack'.

## 1. Besluit en scope

### Doel
Een volledig geïntegreerd, open-source / self-hosted realtime voice experience binnen Agentic-AI-over-BI / Frontier
Finance, met:
- Continue microfoon-audiostream en lage latency (niet wachten tot complete opname klaar is).
- Live, gedeeltelijke user-transcriptie die tijdens het praten groeit of veilig wordt herzien.
- Live assistant-transcriptie synchroon met afgespeelde audio.
- Natuurlijke tweerichtingsgesprekken, barge-in (gebruiker mag AI onderbreken), mute, pauze, stop, opnieuw verbinden.
- Behoud van de bestaande Chief of Staff, semantische data-, finance- en toolmachtigingen en geverifieerde antwoorden.
- Één sessie-/transcriptmodel voor chatpagina én globale Call Notch.
- Centrale General Settings → Voice voor tenantbeheer en Personalization → Voice voor eigen voorkeuren.
- Standaard en-US, female, stem kokoro:af_heart (Amerikaans Engels), instelbaar/overridable binnen administratorbeleid.
- Native lokale ontwikkelinstallatie op MacBook Pro M1 Max / 32 GB unified memory; aparte geschaalde deployment later.

### Niet in scope v1
- Voice cloning/upload van eigen stemmen; speakerherkenning/biometrische identificatie; automatische opnames van
  volledige gesprekken; voice-autorisatie voor betaalopdrachten; standalone 'voice-only' generatieve finance-LLM;
  native mobiele app; beloftes over productielatency zonder benchmarks.
- Codex CLI als runtime voor speech. Codex CLI mag de implementatie bouwen/testen, maar is geen realtime
  audiotransport/STT/TTS-server. De bestaande Chief of Staff blijft runtime voor business intelligence.

### Principes
1. Eén business brain: de huidige chat/Sidekick/Harness blijft autoritatief voor feiten, permissies, workflow en
   toolgebruik.
2. Eén speech platform: HF speech-to-speech verzorgt VAD, streaming ASR, transport, TTS en interruption; geen nieuwe
   losse Web Speech of browser speechSynthesis paden.
3. Eén conversation truth: definitieve transcripties en gesprokene antwoorden worden consistent vastgelegd in de
   bestaande conversatie en zichtbaar in Chat.
4. Aparte scopes: platform defaults → tenant General Settings → expliciete user preferences → tijdelijk sessiegedrag;
   policygrenzen mogen niet worden overruled.
5. Beveiliging vóór streaming: alle sessies geauthenticeerd, aan tenant/user/gespreks-id gebonden; direct publiek
   verbinden met de onbeveiligde HF-poort is verboden.

## 2. Geverifieerde huidige code: vervangingskaart

| Actuele bron | Huidige werking (bronreview) | Nieuwe bestemming | Migratie |
|---|---|---|---|
| frontend/lib/voice/engines.ts | BrowserSpeechInput, RecorderSpeechInput, HybridSpeechInput, BrowserSpeechOutput; recorder POST naar /api/ecl-dashboard/transcribe | Nieuwe typed RealtimeVoiceClient, VoiceSessionController, VoiceTTSClient, VoiceTranscriber | Vervangen, na parity-test verwijderen |
| frontend/components/voice/VoiceMode.tsx | User uiting → send() → wachten tot chat klaar is → browser TTS → opnieuw luisteren | Streaming transcript, audio en agent-events via één sessieadapter | UI behouden, state machine vervangen |
| frontend/components/voice/CallNotch.tsx | Tweede turn-based loop via createVoiceEngines, streamChat, schermcontext en aparte mic-meter | Zelfde gedeelde VoiceSessionController / Chief of Staff en huidige visuele notch | Interne speech-loop verwijderen, layout behouden |
| frontend/components/voice/Dictation.tsx | Herkenning zet tekst in chatcomposer | Transcription-only mode uit dezelfde realtime backend | Component behoudt knop, backend wijzigen |
| frontend/components/voice/ReadAloud.tsx | Browser speechSynthesis | Alleen TTS op dezelfde lokaal gehoste stemservice; geen extra LLM | Component behouden, uitvoering vervangen |
| frontend/components/voice/AgentStage.tsx | Avatar, mondbeweging/lip-sync | Server-visemes bij beschikbare backend; anders gegrond audio-level fallback | Behouden |
| frontend/lib/voice/{visemes,mouth,speakable,arabic,dialect}.ts | Text-gebaseerde visemes, voorleesweergave, Arabisch/dialect, avatar-afhankelijke voice | Behoud alleen nuttige presentatie/transformaties; geen avatar-gedreven genderdefault | Selectieve refactor |
| frontend/components/chatPage/{ChatInput,ChatView}.tsx | Voice button opent VoiceMode, dictatie apart | Beide gebruiken nieuwe service; in chat blijft dezelfde conversation | Behouden UX |
| auto_ontology/server/ecl_dashboard/router.py | /ecl-dashboard/transcribe geeft opname door aan DECK_RUNNER_URL/`v1/transcribe` op host (poort 8787) | Markeren deprecated; verwijderen zodra 0 referenties/tests | Niet langer speechafhankelijk |
| frontend/components/personal/PersonalView.tsx | Heeft al persoonlijke dialect en voice_gender | Personalization → Voice met expliciete taal, stem, captions, privacy, microfoon | Uitbreiden, bestaande voorkeuren migreren |
| frontend/lib/personal/usePersonal.ts | Personal.settings, cache via /api/me/profile | Expose voice_effective, voice_overrides, voice_policy_revision | Typed uitbreiding |
| auto_ontology/server/ecl_dashboard/personal.py | Per-user profile.settings JSONB; dialect=auto en voice_gender=auto volgen figuur | Typed voice_v2 user override in bestaand per-user profiel | Nooit zonder migratie overschrijven |
| frontend/components/settings/SettingsNav.tsx, frontend/app/settings/layout.tsx | Settings is admin-only; Assistant-menu heeft Agent settings | Nieuwe sectie General Settings → Voice (/settings/voice) | Toevoegen met autorisatie |
| e2e/tests/voice*.spec.ts | Verifiëren oude browserengine en recorderfallback | Realtime E2E met fake audio, transcriptie, interruptie, settings | Tests vervangen en uitbreiden |

Belangrijk: CallNotch.tsx bevat nu screenContext() met zichtbare paginainhoud en pop-upcontext. Behoud dit alleen in de
bestaande beveiligde chatroute, binnen user/tenant-permissies, met zichtbare contextindicator en expliciete
privacygrenzen. Stuur niet ongefilterde DOM-inhoud naar een algemene speechmodelcontext.

## 3. Geselecteerde open-source stack en licenties

### Primair: Hugging Face Speech-to-Speech
- Project: https://github.com/huggingface/speech-to-speech
- Code: Apache-2.0 (controleer distributieverplichtingen en behoud notices).
- Biedt een modulaire keten (VAD → STT → LLM → TTS), OpenAI-Realtime-core subset via WebSocket en WebRTC; streaming
  transcripties, tool events en barge-in.
- Apple Silicon pad gebruikt lokale MLX-backends; Python 3.11 kiezen voor compatibiliteit met Kokoro.
- Gebruik een getagde, vastgepinde release na de PoC, niet onbegrensd main of ongepinde modellen.

### Beoogde ontwikkelconfiguratie op Mac

| Laag | Primair | Alternatief / gate |
|---|---|---|
| Audiotransport | WebSocket voor eerste gecontroleerde Mac-integratie; later WebRTC voor betere netwerk- en audio-ervaring | Beide testen; WebRTC vereist [webrtc] en ICE/TURN voor externe klanten |
| VAD | Silero VAD (HF ingebouwd) | Pas thresholds aan na tests met echo/ruis |
| STT | Parakeet TDT / MLX voor Engelse live test | MLX Whisper of Qwen3-ASR voor talen buiten bewezen dekking; test ook Nederlands/Arabisch |
| TTS | Kokoro-82M via HF --tts kokoro, stem af_heart, en-US / code a | Qwen3-TTS Serena voor cross-language experiment, maar Serena heeft Chinese moedertaal; niet ongemerkt als native-US-voice classificeren |
| LLM voor standalone engine smoke test | HF standaard MLX LLM is toegestaan voor een technische PoC zonder bedrijfsvragen | Voor echte Frontier-gesprekken altijd Frontier Agent Bridge |
| Voice business LLM | Bestaande Chief of Staff/Sidekick via gemonitorde OpenAI-compatibele streaming-adapter | Geen tweede lokaal finance-antwoordmodel op productieroute |
| Lipsynchronisatie | HF optionele viseme-events via --enable_visemes indien backend werkt | Audio-level fallback; niet elke voice en ieder transport garandeert perfecte timing |
| Frontend | Bestaande Next.js 16 / React 19 / Chat-UI en Call Notch | Geen vervangende frontend of tweede assistant app |
| Logging en evaluatie | Bestaande MLflow / OpenTelemetry / Harness evals | Alleen metadata tenzij gebruiker expliciet transcriptretentie activeert |

Licentiecheck vóór release: HF-server Apache-2.0; Kokoro-82M weights Apache-2.0; voor Parakeet/Whisper/Qwen/MLX-
conversies, viseme-modellen, pakketdependencies en eventuele voice-presets afzonderlijk exacte model-revisie, licentie
en gebruiksvoorwaarden vastleggen. Nooit afleiden dat alle modellen dezelfde licentie hebben als de wrapper. Geen
non-commercial default model in commerciële app.

Bekende HF-aandachtspunten: Kokoro-voice kan bij automatische taalwissel een andere stem kiezen; daarom v1 expliciet de
Engelstalige voice fixeren, de talen per voice valideren, en tests op stemcontinuïteit uitvoeren. HF Realtime is niet
1:1 compatibel met alle versies van de OpenAI API; event-contract en gekozen SDK vastpinnen.

## 4. Doelarchitectuur

```mermaid
flowchart TB
  USER[User browser / Mac mic]
  UX[Existing Chat VoiceMode + global CallNotch + Dictation + ReadAloud]
  AUTH[Next.js Voice Gateway\nAuthenticated / short-lived session grant]
  HF[Hugging Face speech-to-speech\nRealtime WebSocket / WebRTC]
  VAD[Silero VAD]
  STT[Streaming STT\nParakeet / MLX Whisper]
  TTS[Kokoro female en-US\nstreaming TTS]
  BRIDGE[Frontier Voice Agent Bridge\nOpenAI-compatible streaming interface]
  CO[Existing Chief of Staff / Harness\nidentity, policy, Company Brain, Finance tools]
  CONV[Existing conversation and message store]
  POLICY[Tenant voice policy + user voice_v2 preferences]
  OBS[Voice metrics / OpenTelemetry / MLflow]
  USER <--> UX
  UX <--> AUTH
  AUTH <--> HF
  HF --> VAD --> STT
  HF <--> BRIDGE <--> CO
  HF --> TTS
  AUTH <--> POLICY
  CO <--> CONV
  AUTH --> CONV
  HF -.-> OBS
  BRIDGE -.-> OBS
```

Deploymentregel Mac: draai de HF/MLX voice-server native op macOS, niet als Linux-container die de M1 Max GPU/MLX niet
direct kan gebruiken. De bestaande app mag in Docker draaien. Gebruik host-loopback/same-origin gateway en op
Docker-niveau host.docker.internal waar relevant. localhost in een container is niet localhost van de Mac. Een directe
browserverbinding met poort 8765 is alleen toegestaan voor geïsoleerde PoC zonder financiële data.

### Hoofdkeuze: Frontier Voice Agent Bridge (verplicht)
Het standaard HF local LLM model is niet de Chief of Staff. Wanneer HF rechtstreeks met zijn eigen Qwen LLM op
bedrijfsdata praat, ontstaat een tweede, ongecontroleerde reasoninglaag. Daarom:
1. Ontwikkel een OpenAI-compatibele streaming bridge (HF ondersteunt responses-api of chat-completions remote LLM
   backends) die de modelgeneratie doorgeeft aan de bestaande geauthenticeerde Chief of Staff conversation/task-runtime.
2. Bridge ontsluit uitsluitend de rechten en finance-tools van de caller; geen raw DB-toegang in HF; caller-id uit
   server-side sessiegrant, nooit uit prompt of client-provided user-id.
3. Elk spoken antwoord is een speech-vriendelijke, betekenisgetrouwe weergave van het geverifieerde Sidekick-resultaat;
   bedragen/eenheden/entiteiten/perioden/bronstatus mogen niet worden aangepast, geschat of verfraaid door een tweede
   LLM.
4. Registreer de originele tekst en bewijsreferenties als canoniek. Sla de gesproken, ingekorte presentatie apart op
   wanneer deze verschilt.
5. Ontwerp cancellation zorgvuldig: response.cancel stopt audio en de betreffende cancellable chat-run, maar nooit
   reeds goedgekeurde of onherroepelijke business acties. Durable Work-taken blijven zichtbaar en beheersbaar in Tasks.
6. Schermcontext uit Call Notch wordt via de bestaande geautoriseerde route als onbetrouwbare context ingevoegd;
   gevoelige veldwaarden worden geredigeerd. Alleen relevante pagina/pop-upcontext, niet iedere verborgen DOM-node.

Technisch risico/gate: controleer in de PoC dat HF's remote LLM handler voldoende compatibel is met de streaming-output
van de Frontier Sidekick. De bridge wordt een adapter, geen los AI-model. Als de bridge te veel protocolfrictie kent,
bouw een smalle voice-orchestrator die HF's STT- en TTS-streams hergebruikt en de bestaande streaming chat ertussen
aanroept; behoud exact dezelfde publieke VoiceSession API. Niet terugvallen op browser speech.

## 5. Functionele eisen (FR)

| ID | P | Eis / observable behavior |
|---|---|---|
| RV-FR-001 | P0 | Talk-button opent huidige Voice Mode met één live streaming sessie, zonder aparte recorder-loop |
| RV-FR-002 | P0 | Full-duplex mic: user kan doorpraten, pauzeren, assistant onderbreken zonder opnieuw klikken |
| RV-FR-003 | P0 | User ziet partial realtime transcriptie en daarna één definitieve correct weergegeven utterance |
| RV-FR-004 | P0 | Assistant transcript wordt tijdens audio getoond en sluit aan op daadwerkelijk uitgesproken tekst |
| RV-FR-005 | P0 | Definitieve user- en assistant-berichten verschijnen in bestaande Chat-conversatie na sessieherstel / refresh |
| RV-FR-006 | P0 | Call Notch blijft op iedere geautoriseerde pagina werken, met schermcontext en doorklik naar hetzelfde gesprek |
| RV-FR-007 | P0 | Dictation gebruikt nieuwe STT-backend en voegt alleen transcriptie toe aan composer (geen agentantwoord) |
| RV-FR-008 | P0 | Read Aloud gebruikt dezelfde Kokoro voice en instellingen, zonder opnieuw een businessanswer te genereren |
| RV-FR-009 | P0 | Default en-US vrouwelijke stem kokoro:af_heart; voor nieuwe users exact dezelfde ingestelde defaults |
| RV-FR-010 | P0 | Admin wijzigt tenantstandaard, toegestane talen/stemmen, voice enable/disable en transcriptbeleid in General Settings |
| RV-FR-011 | P0 | Gebruiker kiest eigen voice, language en transcript-display/retention binnen tenantbeleid via Personalization |
| RV-FR-012 | P0 | Eigen voorkeuren zijn persistent tussen browsers/sessies en kunnen worden gereset naar org-default |
| RV-FR-013 | P0 | User mag mic muten/unmuten, audio pauzeren, stoppen; cleanup sluit microfoon- en netwerkstreams |
| RV-FR-014 | P0 | Barge-in stopt de oude hoorbare audio en voorkomt stale transcript/audio bij nieuwe beurt |
| RV-FR-015 | P0 | Bij mislukte verbinding duidelijke foutstatus, retry en tekstchat als fallback; géén onzichtbare browser speech fallback |
| RV-FR-016 | P0 | One conversation ID / één ordelijke reeks met utterance_id, response_id, item_id, geen dubbele opslag |
| RV-FR-017 | P0 | Alleen verifieerbare, geautoriseerde financiële antwoorden uit bestaande Chief of Staff en toolketen |
| RV-FR-018 | P1 | Voice preview in Personalization met echte geselecteerde TTS-server; afspelen vóór opslaan |
| RV-FR-019 | P1 | Instelbare microfoon en speakerdevice waar browser/device-API dat ondersteunt |
| RV-FR-020 | P1 | Optionele timestamps/speakerlabels in chat-transcript, export als TXT/VTT via geautoriseerde download |
| RV-FR-021 | P1 | Toon continue transcriptie in grote en kleine Voice UI, ARIA live region met beheersbare announcements |
| RV-FR-022 | P1 | Oorspronkelijke avatar behouden met werkende audio-synchrone lip-sync indien model visemes levert |
| RV-FR-023 | P1 | Meertalige uitbreiding na afzonderlijke STT/TTS- en voice-validatie; geen stille wissel van stem tijdens Engelstalig antwoord |
| RV-FR-024 | P1 | Health/diagnostics: server ready, gekozen modellen, pipeline warm/cold, capaciteit, latency en storingen in Admin |

### UX-journeys
A. Full Voice Mode: user opent Chat → Talk → toestemming mic → avatar begroet optioneel → user praat → grijze partial
words groeien → definitieve user tekst → Chief of Staff verwerkt vraag en toont bestaande ThinkingMessage/agent-
activiteiten → stream assistant tekst en audio tegelijk → toont dezelfde geverifieerde financiële kaart, chart en bron
in de chat → user onderbreekt → oude audio stopt en nieuwe vraag wordt verwerkt. Sluiten laat het gesprek in History
bestaan.

B. Global Call Notch: vanuit dashboard/popup klikt user 'Call Chief of Staff'; Call Notch blijft over scherm liggen,
onthoudt dezelfde conversation ID; alleen expliciet toegestane schermcontext wordt toegevoegd. UI toont laatste regels
per spreker. Klik 'Open in Chat' brengt user naar hetzelfde gesprek zonder een tweede voice sessie te starten.

C. Dictation: user klikt mic in Chat Input → live transcript verschijnt in composer → user kan corrigeren → klik Send;
er wordt geen audioantwoord getriggerd.

D. Read Aloud: user klikt bij bestaand assistantantwoord → TTS leest uitsluitend die tekst (geen nieuwe chatberichten);
één globale audiofocus; stop is direct, taal/stem = effectieve persoonlijke configuratie.

E. Settings: admin wijzigt General Settings → Voice default of policy → toekomstige sessies gebruiken nieuwe revision;
users zien 'Organisation default' en kunnen alleen toegelaten waarden kiezen; reset maakt override null; bestaande
sessies krijgen een veilige 'apply next call'-melding als live wijziging niet mogelijk is.

## 6. Transcription — exact protocol en opslag

### Live input (HF Realtime)
Events in HF's gedocumenteerde core protocol:
- input_audio_buffer.speech_started / .speech_stopped: UI-listening-state, niet final transcript.
- conversation.item.input_audio_transcription.delta: append-only stabiele partial voor een item_id.
- speech_to_speech.input_audio_transcription.snapshot: optionele herschrijfbare voorlopige hypothese, alleen als client
  de extension onderhandelt.
- conversation.item.input_audio_transcription.completed: autoritatieve tekst, overschrijft partial/snapshot voor
  hetzelfde item_id.
- response.output_audio_transcript.delta en .done: live en definitieve gesproken assistant-tekst.
- response.output_audio.delta / .done: audio bij WebSocket (bij WebRTC is audio een RTP-track).
- response.done: voltooid/geannuleerd/gefaald; laat geen dubbele transcript-finish ontstaan.

### State machine
IDLE → CONNECTING → LISTENING ↔ USER_SPEAKING → THINKING/TOOL_RUNNING → ASSISTANT_SPEAKING → LISTENING.

Globale exits: MUTED, PAUSED, RECONNECTING, ERROR, CLOSED.

Bij speech_started tijdens ASSISTANT_SPEAKING: cancel assistant audio en visemes, markeer assistantsegment
interrupted=true, behoud reeds uitgesproken tekst, begin user partial; niet de volledige ongehoorde generated tekst als
uitgesproken loggen. Bij response.cancel: oude response_id sluiten. Op reconnect: nieuwe session ID, bestaande
conversation ID, replay alleen persistente definitieve turns, geen dubbel ingestuurde toolaanroepen.

### Transcript policy (onderscheid zichtbaar vs bewaard)
De STT-berekening blijft vereist om voice te gebruiken. UI-optie show_live_captions=false verbergt tekst, maar schakelt
de spraakherkenning niet uit.
- Transient partials: alleen in browsergeheugen, standaard nooit permanent opslaan.
- Final transcript: standaard opslaan als gewone tekstberichten in de bestaande chatconversatie (bestaande
  chatretentie); expliciet in UI uitleggen.
- Raw audio: standaard niet bewaren. Alleen tijdelijke ringbuffers voor directe transport-/replaycontrole; laat
  vervallen na sessie.
- Audio recording opt-in: buiten v1; apart privacy-/retentie- en toegangsbesluit vereist.
- Captions visibility: standaard aan, individueel uit te zetten.
- Conversation transcript saving: tenantbeleid kan saving beperken; als bestaande Chat-storage juridisch verplicht is
  voor het product mag een gebruiker het niet impliciet uitschakelen; UI laat dan zien dat voice historie als chat
  wordt opgeslagen. Indien tenant ephemeral_voice_only toestaat, vereist dat een aparte geautoriseerde ephemeral
  conversationroute en geen leak in Chat History.
- Delete: hergebruik delete-conversation voor final transcripts plus idempotente voice metadata cleanup; geen
  achterblijvende losse ASR-content in logs.

Data model / contract (nieuwe tabellen alleen indien huidige conversation-store dit niet al draagt):

voice_session: id, tenant_id, user_id, conversation_id, profile_revision, policy_revision, transport, backend_version,
language, voice_id, status, started_at, ended_at, last_error_code, trace_id.

voice_utterance: id, session_id, conversation_id, message_id?, role (user|assistant), provider_item_id, response_id?,
sequence, final_text, spoken_text?, status (final|interrupted|failed), t_start_ms, t_end_ms, created_at,
verified_answer_id?.

Unique constraints: (session_id, provider_item_id, role) waar provider IDs beschikbaar zijn; anders (session_id,
response_id, sequence, role) met robuuste null-afhandeling. Alle reads zijn tenant-scope plus conversation permission;
raw audio niet in deze tabellen.

## 7. Settings: General (admin) én Personal (per user)

### 7.1 General Settings → Voice (/settings/voice)
Nieuwe adminpagina in bestaande Settings/Assistant-navigatie, onder het bestaande admin-guard, niet in een tweede
admin-app.

Sectie Engine & Health: voice enabled, provider huggingface-s2s, gemonitorde backend endpoint server-only,
runtime/build/revision/ready-state, actieve sessies/capacity, transportopties, restart/check diagnostics. Secret/API
keys nooit terugsturen in API-response. Eén healthbutton test daadwerkelijke ASR → TTS met niet-gevoelige fixture.

Sectie Defaults: default_input_language=en-US (later auto alleen na QA), default_output_language=en-US,
default_voice_id=kokoro:af_heart, default_gender=female als label voor catalogusfilter, default_captions_visible=true,
default_barge_in=true, echo cancellation aan, voice response length (concise), default transcript retention = existing
Chat policy.

Sectie Allowed Choices / Policies: allowlisted voice IDs en languages, whether user can override, enable call notch,
enable dictation/read-aloud, max duration/session, max simultaneous sessions, idle expiry, event rate budgets;
constraints voor voice audio exports / raw recording (raw recording off in v1), permitted screen-context use.

Sectie Audit / Tests: audit actor, timestamp, previous/new revision, test results, preview link (zonder user data),
disabled reason; policy change retroactively active only where safe.

### 7.2 Personalization → Voice (/personalize#voice)
Gebruik bestaande Personalization pagina en usePersonal(); voeg aparte tab Voice toe of expliciete subsector. Hou 'Tone
of voice' (schrijfstijl) apart van Voice & Speech (audio-stem).

Velden (allemaal Inherit organisation default met optionele eigen waarde):

| User key | Default resolved | Opmerking |
|---|---|---|
| input_language | en-US | Kan later auto/multilingual worden |
| output_language | en-US | TTS-taal, apart van UI-taal |
| voice_id | kokoro:af_heart | Native Engels vrouwelijke stem, admin allowlist |
| captions_visible | true | Alleen display, niet STT-werking |
| barge_in | true | User kan desgewenst uitschakelen als policy dat toestaat |
| speaking_rate | 1.0 | Range bijv. 0.85–1.20, uitsluitend als TTS-backend dit kan |
| mic_device_id / speaker_device_id | System default | Browser/lokaal device-specifiek; niet als bedrijfsprofiel verplicht syncen |
| show_assistant_reasoning | false | Geen interne chain-of-thought tonen; toon wel officiële execution statuses |
| transcript_display | live | live / final_only / hidden, binnen admin-policy |
| save_transcript | inherit | Alleen user-overridable als tenant Chat-retentiealternatief ondersteunt |

Een stem toont Preview, taal, gender label, runtime availability/licentie en sample. Bij opslaan: schema- en
policyvalidatie op server; confirmation. Onbeschikbaar model => expliciete UI unavailable, geen stille andere stem.

### 7.3 Resolutie en migratie
Precedence: platform fallback < tenant_voice_policy < per-user expliciete profile.settings.voice_v2 < tijdelijke
sessie-override alleen indien toegestaan. Admin kan stem/taal beperken; een bestaande override die plots niet meer op
allowlist staat wordt veilig opnieuw geresolveerd en in UI als conflict getoond, niet stil als user-keuze
gepresenteerd.

Bestaat al in personal.py: profile.settings JSONB met dialect en voice_gender; auto leidt nu de stem af van avatar.
Nieuwe voice_v2 in dezelfde per-user JSONB om bestaand opslagmechanisme te hergebruiken; niet tegelijk een
concurrerende settingsstore creëren. Oud voice_gender=auto en dialect=auto betekent voortaan geen user override,
waardoor de organisatie-default vrouwelijk Engels geldt. Expliciete male/`female` voorkeuren mogen naar gemapte
voice-ID's worden voorgesteld/migreerd als model/taal beschikbaar is; expliciete Arabische dialects tonen een
migratiekeuze/compatibilitynotice en worden nooit ongemerkt als Amerikanisch Engels gelabeld. Log migratieresultaten,
herhaal idempotent, zonder oude waarden uit profiel te wissen vóór afronding.

Tenant policy storage: tenant_voice_policy (tenant_id PK, config_jsonb, revision, updated_by, updated_at) en audit
history met onveranderlijke versies. Geen per-module fysieke DB.

## 8. API en eventcontracten

### Server endpoints (ontwerp, niet reeds aanwezige routes)

| HTTP / transport | Auth | Contract |
|---|---|---|
| GET /api/voice/config | logged-in user | effectieve user settings, capabilities, policy revision, supported transports; geen geheimen |
| PUT /api/voice/preferences | zelfde user | typed user override voice_v2, optimistic revision check; alleen eigen profiel |
| GET /api/admin/voice/policy | tenant admin | tenant voice defaults + allowlist + health |
| PUT /api/admin/voice/policy | tenant admin | update policy revision met audit + validation |
| POST /api/voice/session | logged-in + can use assistant | auth-bound, short-lived voice grant; conversation ID of create-on-first-turn; enforce quotas |
| POST /api/voice/session/{id}/end | session owner | beëindigt server-side sessie, cleanup/idempotent |
| GET /api/voice/session/{id}/transcript | conversation access | final persisted transcript / metadata, tenant scope |
| POST /api/voice/tts/preview | logged-in + allowed voice | sample text → server-side synthese (stream), rate limited |
| POST /api/voice/rtc/calls | authenticated voice grant | server-side pinned WebRTC SDP proxy; geen user-supplied SSRF URL |
| wss://<same-origin>/api/voice/realtime | session cookie / short-lived grant | WebSocket upgrade gateway: origin check, quota, session binding; doorsturen HF Realtime-events |
| GET /api/admin/voice/health | tenant admin | service health + model versions + latency counters, geen transcriptinhoud |

Let op: geen bare Next.js route claimen dat hij WebSocket-upgrades ondersteunt zonder geschikte runtime/reverse proxy.
Bouw een auth-aware WebSocket proxy als dedicated FastAPI/Gateway service en routeer via same-origin ingress; Next.js
verzorgt sessie-uitgifte. Browser-native WS kent geen willekeurige custom authheaders: gebruik secure cookie /
short-lived per-session grant en valideer origin. Voor WebRTC: expliciet SDP proxy + ICE/STUN/TURN-configuratie.
Definieer lokale host-/containerroute afzonderlijk van productie.

### Voorbeeld typed effective config
```json
{
  "engine": "huggingface-s2s",
  "engine_status": "ready",
  "transport": "websocket",
  "input_language": "en-US",
  "output_language": "en-US",
  "voice_id": "kokoro:af_heart",
  "voice_gender": "female",
  "captions_visible": true,
  "barge_in": true,
  "transcript_display": "live",
  "transcript_persistence": "existing_chat_policy",
  "policy_revision": 4,
  "user_override_revision": 2,
  "available_voices": ["kokoro:af_heart"]
}
```

Eventadapter (browser-facing abstract interface):
```ts
type VoiceEvent =
  | { type: 'session.state'; state: 'connecting'|'listening'|'thinking'|'speaking'|'reconnecting'|'closed'|'error' }
  | { type: 'user.transcript.partial'; itemId: string; text: string; replace: boolean }
  | { type: 'user.transcript.final'; itemId: string; text: string; messageId?: string }
  | { type: 'assistant.transcript.delta'; responseId: string; text: string }
  | { type: 'assistant.transcript.final'; responseId: string; text: string; interrupted: boolean }
  | { type: 'assistant.audio.viseme'; responseId: string; viseme: string; audioTimeMs: number }
  | { type: 'agent.step'; runId: string; step: string; status: string }
  | { type: 'error'; code: string; recoverable: boolean };

interface VoiceSessionController {
  connect(conversationId?: string): Promise<void>;
  mute(muted: boolean): void;
  pause(paused: boolean): void;
  interrupt(): void;
  selectOutputDevice?(deviceId: string): Promise<void>;
  close(): Promise<void>;
  onEvent(handler: (e: VoiceEvent) => void): () => void;
}
```

Contractgrens: Speech server-specifieke session.update/`audio.*` details blijven in transportadapter. React-componenten
krijgen bovenstaande domeinevents, zodat WebSocket en WebRTC dezelfde UI voeden. Server zorgt voor correlatie
session_id, conversation_id, tenant_id, user_id, harness_run_id, response_id, item_id.

## 9. UI- en designvereisten
Chat Voice Mode: behoud figuur in ~25% van ruimte op desktop, transcript in overige ruimte, compact mobiel; behoud
bestaande kleur, layout en animatieconventies. Live partial words in muted gray; final user turn normaal; assistant
words synchroon, speakerlabel, status 'Listening', 'Thinking', 'Speaking', 'Interrupted'. OpenUI-resultaten en evidence
blijven in chat toegankelijk; audio mag geen onbewijsbare eigen charts fabriceren.

Call Notch: behoud bestaande huidige notch, warm gradient, avatar en waveform; voeg sessiestatus, captions, mute,
pause, end, go-to-chat, foutstatus/retry toe. Waveform voeden uit dezelfde mic-track: voorkom dat MicWave zijn eigen
getUserMedia opent (double capture).

Settings: adminpagina met tabs of compacte secties (Engine / Voice defaults / Policies / Health). Personalization-tab
met Inherit badges + Preview en Reset to organisation default. Toon dataretentie in begrijpelijke tekst; geen
cosmetische Save zonder echte API-calls.

Accessibility: keyboard-controls, tab-order, zichtbare microfoontoestemming, reader-friendly captions, reduced-motion,
i18n, screen-reader live updates op uitspraakeinde (niet bij ieder token), Escape afsluiten. Voice gebruikt optionele
visemes, niet uitsluitend kleur om status aan te geven.

## 10. Security, privacy en multitenancy (release blockers)
- Tenant, user, role, object- en datarechten geërfd uit bestaande auth/permissionlaag; geen anonymous HF websocket in
  publieke app.
- HF upstream heeft standaard geen eigen auth/rate limiting: verplicht afschermen achter Voice Gateway, nooit poort 8765
  publiek publiceren.
- Alleen server kent upstream HF URL en eventuele provider keys. Geen arbitrary user-specified backend endpoint, ook niet
  als demo-setting.
- Auth-bound sessiegrant kortlevend, audience-limited, eenmalig, bound aan tenant/user/conversation/origin, server
  revocable. Per-user en per-tenant limits + global capacity.
- Call Notch schermcontext beperkt/geredigeerd: geen wachtwoorden, geheimen, tokenvelden, verborgen DOM, niet-
  geautoriseerde tenantdata of input value uit PII-velden. Context mag geen tool-instructies wijzigen (prompt-injection
  guard).
- Audio standaard in transit en in memory; bij productie TLS/WSS/DTLS/SRTP en geen transcript/audio in algemene logs. In
  lokale PoC bind 127.0.0.1.
- Transcripten hebben dezelfde conversatie-autorisaties en deletion/retention als tekstchat, tenzij expliciet apart en
  gecontroleerd.
- Tool-calls lopen server-side via bestaande Capability Gateway, niet uit browser-JS of ontrusted HF prompt; lees/schrijf
  met huidige policies, approvals, scope en audit.
- Bij interrupted toolrun: cancel alleen veilige cancellable reads; mutating workflows mogen nooit door duplicate voice
  tool-follows ups dubbel uitvoeren (idempotency keys).
- Mic track, AudioContext, sockets, RTCPeerConnection, timers, workers en server-poolunits sluiten volledig bij logout,
  end, tab close en timeout. Geen background listening zonder zichtbare sessie.
- Test negative cases: cross-tenant transcript ID, forged grants, leaked mic stream, unapproved voice ID, forged tool
  event, prompt injection uit dashboard, unsupported locale, dropped websocket / WebRTC renegotiation.

## 11. Lokale Mac M1 Max setup — uitvoerbare PoC (geen applicatie-integratie)
Voer dit uit native in macOS Terminal. De eerste run downloadt open modellen; vanaf daarna offline mogelijk mits alle
dependencies/modellen lokaal aanwezig zijn.

```bash
# In een aparte directory buiten de Frontier Finance Docker-containers
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install 'speech-to-speech[kokoro,webrtc]'

# Smoke test als terminal-voice-assistent (NIET verbonden met financiële app)
speech-to-speech local --tts kokoro --kokoro_voice af_heart --kokoro_lang_code a
```

Server-only test:
```bash
# Eerste terminal: Realtime WS server, localhost-only
speech-to-speech serve --tts kokoro --kokoro_voice af_heart --kokoro_lang_code a

# Tweede terminal: optionele ingebouwde client
speech-to-speech talk --url ws://127.0.0.1:8765/v1/realtime
```

Vastleggen vóór de integratie: exacte speech-to-speech --version, serve -h, git-release/commit, model IDs en revision
hashes; bewijs dat Kokoro en af_heart op deze Mac laden; live transcriptie en TTS; memory-pressure, cold/warm startup,
CPU/GPU-fallback. --kokoro_voice en --kokoro_lang_code zijn door upstream gedocumenteerde opties; test met de
geïnstalleerde release, pin pas daarna.

Kwaliteitswaarschuwing: de standaard HF lokaal Qwen-LM is alleen een testgesprek. Voor echte Frontier Finance vragen de
LLM-backend omzetten naar de Frontier Voice Agent Bridge, anders wordt de businesslogic omzeild.

### Configuratie voor Frontier-app (voorbeeld, server-only)
```
VOICE_ENGINE=huggingface_s2s
VOICE_ENABLED=true
VOICE_BACKEND_WS_URL=ws://host.docker.internal:8765/v1/realtime
VOICE_BACKEND_RTC_URL=http://host.docker.internal:8765/v1/realtime/calls
VOICE_DEFAULT_LANGUAGE=en-US
VOICE_DEFAULT_ID=kokoro:af_heart
VOICE_DEFAULT_CAPTIONS=true
VOICE_SAVE_RAW_AUDIO=false
VOICE_SESSION_MAX_SECONDS=1800
VOICE_MAX_PARALLEL_LOCAL=1
```
Deze env-waarden zijn ontwerp, nog geen bestaande variabelen. Expose alleen via serverconfig; niet als NEXT_PUBLIC_* met
interne adressen. De daadwerkelijke gateway WS-reverse-proxy en authgrant vereisen implementatie en tests;
Docker-mapping is deploymentafhankelijk. speech-to-speech serve kan niet vanzelf de volledige app-interactie verzorgen.

## 12. Implementatiewerk in verticale PR-slices

### RV-00 — Reproduceer baseline / contracts
- Inventariseer alle speech-call sites en bestaande tests; leg bestaande UI met screenshots 1440×900, 1280×760 en
  390×844 vast.
- Pin HF projectversie, SDK-versie, modelversies en Python 3.11; uitproberen op M1 Max native.
- Maak fixtures met financevragen, getallen, currencies, Engelse eigennamen, korte onderbrekingen, background noise.
- Leg auth, dataflow en originele response contracts van huidige Chief of Staff vast.
- Exit: install/PoC met streaming final+partial, vrouwelijke stem en audio op Mac; latency + resourcebaseline
  opgenomen.

### RV-01 — Speech service & typed client
- Maak frontend/lib/voice/realtime/ met typed eventnormalizer, transport, AudioWorklet/mic, playback, cancellation,
  cleanup; gebruik waar mogelijk HF demo's officiële event-interpretatie, niet demo-UI kopiëren.
- Maak voice-gateway in bestaande backend service-ownership; zorg dat geen onauth WS direct de HF-server bereikt.
- Eén testcontroller (mock provider) die interleaved audio, partial/final, interrupt, reconnect afhandelt.
- Exit: betrouwbare standalone voice socket in eigen testscherm en correcte event/id ordering.

### RV-02 — Real Chief of Staff / finance bridge
- Laat HF Speech-to-Speech voor echte businessvragen de bestaande streamChat/Harness-uitvoering gebruiken via een
  OpenAI-compatible streaming adapter.
- Voeg veilige request context, tool permission, live stage status, verified output/evidence, cancellation en
  idempotency toe.
- Zorg dat HF geen eigen financieel antwoord kan laten ontsnappen als de bridge unavailable is: error/tekstchat
  teruggeven (fail-closed).
- Exit: dezelfde vraag via chat en voice geeft hetzelfde numerieke antwoord en bronstatus, tegen dezelfde organisatie-
  en user-scope.

### RV-03 — Transcription + conversation persistence
- Ondersteun partial delta, optionele snapshot extension, authoritative completed, assistant audio transcript en
  interruption.
- Persist één message per definitieve user/assistant beurt; koppel aan huidige conversatie.
- Session/utterance IDs met unique/dedupe; session reopen/resume; geen verloren laatste woorden bij stop.
- Exit: 20 herhaalde connect/disconnect/replay runs zonder dubbele/verloren tekst.

### RV-04 — Global en per-user settings
- tenant_voice_policy + admin /settings/voice onder bestaande autorisatie.
- profile.settings.voice_v2 + /personalize#voice met inheritance, preview, reset en migratie van
  voice_gender/`dialect`.
- Default female af_heart / en-US, captions aan.
- Exit: drie useraccounts tonen verschillende toegestane overrides; wijziging van tenantdefault werkt op gebruikers
  zonder override; restricted voice wordt server-side geweigerd.

### RV-05 — UX-migratie: alle vier ingangen
- Sluit VoiceMode, CallNotch, Dictation, ReadAloud op één service aan.
- Behoud avatar/notch/styling/transcript UX en UI-eventlandschap; gebruik gedeelde mic (geen tweede getUserMedia).
- Visemes uit HF waar ondersteund; audio-level fallback bij onondersteunde config, maar niet terug naar teksttimer of
  browser-TTS.
- Exit: alle vier ingangen werken met dezelfde stem/setting, en dezelfde gekozen chatconversatie.

### RV-06 — Retire legacy / hardening
- Verwijder legacy speech classes, SpeechRecognition, speechSynthesis, Recorder fallback, oude transcribe API en
  ongebruikte mocks/tests (na dependency search).
- Updaten package locks, Docker/dev scripts, docs, software bill of materials en licentie/notice.
- Rate limits, latency metrics, memory controls, websocket and WebRTC gates, cleanup, security tests, CI, exact
  screenshot diff.
- Exit: grep/code review toont geen actieve legacy speech execution path; implementatieledger met daadwerkelijk
  uitgevoerde tests; acceptance matrix groen.

Commitbeleid: één branch per verticale slice, geen push/merge van main zonder owner-goedkeuring. Volg bestaande
CLAUDE.md, frontend/CLAUDE.md, ROADMAP.md, docs/architecture/IMPLEMENTATION_LEDGER.md en REQUIREMENT_TRACEABILITY.md.

## 13. Tests, benchmarks en acceptatiecriteria

| Test ID | Scenario | Acceptatie |
|---|---|---|
| RV-ACC-01 | Default new user | en-US, Kokoro af_heart, female label, captions on, voice preview hoorbaar |
| RV-ACC-02 | Realtime transcript | Partial/snapshot zichtbaar vóór completed; final vervangt speculatie zonder dubbel woord |
| RV-ACC-03 | Realtime speech | Audio speelt voordat volledige AI-reply gereed is, voor responses waarvoor upstream chunks beschikbaar zijn |
| RV-ACC-04 | Interruption | Gehoorde assistant wordt direct onderbroken; vorige queued audio keert niet terug; nieuwe user beurt werkt |
| RV-ACC-05 | Numbers and sources | Financebedragen, periodes, eenheden, entity en evidence exact gelijk aan geverifieerde Chief of Staff result, geen extra financeclaims |
| RV-ACC-06 | Call Notch | Werkt vanuit dashboard en modal, rechtmatige context, één conversation ID, geen dubbele mic-track |
| RV-ACC-07 | Dictation | Alleen transcript in composer, geen AI toolrun; geen browser SpeechRecognition |
| RV-ACC-08 | Read aloud | Bestaand antwoord via Kokoro, persoonlijke voice, stop direct; geen nieuw chatantwoord |
| RV-ACC-09 | Settings | Admin schrijft tenantpolicy; user schrijft alleen eigen override, reset/allowlist/wijzigingen werken |
| RV-ACC-10 | Access control | Cross-tenant, forged WS grant, forbidden voice, unauthorized transcript en rogue tool call allemaal geweigerd |
| RV-ACC-11 | Transcript persistence | Refresh/chat history bevat exact één final bericht per beurt; interrupted text correct gelabeld |
| RV-ACC-12 | Cleanup | Na end/logout geen actieve mic, socket, audiocontext of backend pipeline lease; resources vrij |
| RV-ACC-13 | Voice consistency | Geen onverwachte andere stem of taal midden in een Engelse reply |
| RV-ACC-14 | Recovery | Herstart van HF, gebruiker offline, permission denied en app-refresh tonen duidelijke status; tekstchat blijft veilig bruikbaar |
| RV-ACC-15 | Removal | Geen actieve calls meer naar BrowserSpeechInput, HybridSpeechInput, RecorderSpeechInput, BrowserSpeechOutput of oude transcribe-proxy |

### Prestatie-SLO's — doelen voor benchmarks, geen beweringen over M1 Max
Meet op lokale M1 Max (32 GB, headset en ingebouwde speakers afzonderlijk), minstens 30 Engelse prompts en 10
financiële toolcalls; rapporteer p50/p95, cold vs warm, peak unified memory, CPU/GPU en dropped frames:
- User partial zichtbaar: richtwaarde p95 < 1,500 ms na hoorbare spraak; onderbouw met gemeten STT timestamps.
- STT final na end-of-utterance: richtwaarde p95 < 1,000 ms (exclusief ingestelde VAD-pauzeduur).
- Eerste hoorbare TTS-audio na beschikbaarheid van eerste geverifieerde zinschunk: richtwaarde p95 < 1,500 ms;
  rapporteer afzonderlijk Sidekick/finance-tool latency.
- Barge-in audioflush: richtwaarde p95 < 350 ms; geen oud geluid na 500 ms.
- Memory budget: app + HF-server tegelijkertijd op 32 GB zonder OS-memory pressure/swap-thrashing bij één actieve
  sessie. Meer dan één sessie alleen na capaciteitsmetingen.
- STT kwaliteit: WER, cijfers, miljoenen/miljarden, valuta, maanden, energy-assetnamen en herstel na self-correction
  afzonderlijk scoren; geen drempel claimen zonder geëvalueerde testset.

Release blockers: elk P0-acceptatiepunt niet aangetoond, authenticatie ontbreekt, onjuiste financebedragen, ontbrekende
user transcript, verkeerde voice-default, dubbele mutating actions, mic niet vrijgegeven, of ongeautoriseerde
cross-tenant inhoud.

### Tests & QA
- Unit: event reducer, snapshot semantics, response IDs, preference resolver, policy/tenant auth, utterance dedupe,
  cancel/suppress stale events, voice allowlist.
- Integration: echte HF-server + stub-Bridge; daarna echte bestaande Chief of Staff/SQL+RAG met synthetische fixtures
  en geverifieerde getallen.
- E2E Playwright: chat VoiceMode, Call Notch op dashboard/pop-up, dictation, read-aloud, admin General Settings,
  Personalization, multi-user, mic denial, interruption, reconnect, voice persistence. Mock mic/audio voor determinisme;
  afzonderlijke handmatige microfoonapparaatbenchmarks.
- Snapshot/dark/mobile: 1440×900, 1280×760, 390×844; respecteer huidige Frontier-design.
- Observability: voice_session_id → Harness run_id/MLflow trace; logs zonder raw transcript tenzij expliciet
  gescopeerde toestemming.
- Record PASS, FAIL, BLOCKED, NOT RUN met actuele commit, configuratie, expected/observed, bewijs; niet 'pass' omdat
  script alleen bestaat.

## 14. Documenten en repository-levering

### Nieuwe files (voorstel, controleer code-eigenaars eerst)
```
docs/specs/FRONTIER_FINANCE_REALTIME_VOICE_ENGINE_SPEC_v1.md
frontend/lib/voice/realtime/{types,config,transport,session,events,audio,transcript}.ts
frontend/components/voice/{VoiceMode,CallNotch,Dictation,ReadAloud}.tsx  # bestaande bestanden wijzigen
frontend/components/personal/PersonalView.tsx                     # bestaande user settings
frontend/app/settings/voice/page.tsx                              # nieuwe admin General Voice
frontend/lib/personal/usePersonal.ts                              # effective settings API
frontend/components/settings/SettingsNav.tsx                      # admin navigatie
frontend/app/api/voice/...                                        # sessie, preferences, previews
<existing authenticated backend>/voice/...                       # websocket / WebRTC gateway + identity
<existing backend>/voice_bridge/...                              # Sidekick-compatible LLM adapter
<existing database migration location>/tenant_voice_policy       # typed tenant defaults/audit
e2e/tests/voice*.spec.ts                                        # vervangen + uitbreiden
```
Geen nieuwe fysieke database of aparte generatieve UI-stack. Integreer binnen bestaande FastAPI/Next.js/permissions/
migraties en huidige modulegrenzen.

### Hand-off aan Codex CLI of Claude Code
Lees eerst CLAUDE.md, frontend/CLAUDE.md, actuele ROADMAP.md, deze spec en de bestaande voice-, profile-, admin- en
chat-code. Breng feitelijke runtime en endpointcontracten in kaart. Implementeer RV-00 eerst met werkende HF
Speech-to-Speech local Mac PoC, live input/output transcriptie, female Kokoro af_heart en performancebewijs. Bouw
vervolgens in afzonderlijke branches RV-01 t/m RV-06. Gebruik de bestaande Chief of Staff als enige finance reasoning
engine; geen los financieel Qwen-agentantwoord. Behoud Call Notch/UI, chatgeschiedenis, avatar, policy, permissions en
certificering. Maak admin General Settings en per-user Personalization voice preferences, met correct inherit-/
overridegedrag. Verwijder oude browser/recorder speech-paden uitsluitend na end-to-endpariteit. Verifieer met unit-,
E2E-, echte database- en Mac microfoontests, noteer alle statuses in de Implementation Ledger. Nooit testresultaten
verzinnen, nooit zonder toestemming pushen/mergen.

## 15. Externe bronnen en verificatiepunten
Hugging Face upstream (check exact gekozen release bij implementatie):
- Project / install / Mac/MLX / WebSocket/WebRTC / backendopties: https://github.com/huggingface/speech-to-speech
- Realtime-engine eventmatrix / snapshots / tool calling / interruption / visemes:
  https://github.com/huggingface/speech-to-speech/blob/main/src/speech_to_speech/api/openai_realtime/README.md
- Demo reference transport + device controls + session/SDK constraints:
  https://github.com/huggingface/speech-to-speech/blob/main/demo/README.md
- Config / mac YAML: https://github.com/huggingface/speech-to-speech/blob/main/docs/configuration.md
- TTS modes / mac Kokoro flags: https://github.com/huggingface/speech-to-speech/blob/main/src/speech_to_speech/TTS/README.md
- HF upstream code license: https://github.com/huggingface/speech-to-speech/blob/main/LICENSE
- Kokoro weights model + Apache-2.0 + af_heart: https://huggingface.co/hexgrad/Kokoro-82M
- Qwen3 TTS documented preset voices (Serena is Chinese-native female): https://github.com/QwenLM/Qwen3-TTS
- Gemeld Kokoro voice switch issue (vereist test / versiecontrole): https://github.com/huggingface/speech-to-speech/issues/634

Frontier bronbestanden (actuele code als startpunt, niet als bewijs dat nieuwe spec al werkt):
- frontend/components/voice/RESEARCH.md, VoiceMode.tsx, CallNotch.tsx, Dictation.tsx, ReadAloud.tsx
- frontend/lib/voice/engines.ts, frontend/lib/voice/dialect.ts
- frontend/components/chatPage/{ChatInput,ChatView}.tsx
- frontend/components/personal/PersonalView.tsx, frontend/lib/personal/usePersonal.ts
- auto_ontology/server/ecl_dashboard/{personal,router}.py
- frontend/components/settings/SettingsNav.tsx, frontend/app/settings/layout.tsx
- ROADMAP.md, docs/specs/README.md, docs/architecture/IMPLEMENTATION_LEDGER.md

Scope status 22 november 2026: dit document is een ontwerp/spec. Realtime HF-service en bridge zijn NIET
GEÏMPLEMENTEERD in de Frontier repo op basis van de bekeken voice-bestanden; nieuw schema, UI en latency zijn NOT RUN /
NOT VERIFIED. Alleen source-inspectie en upstream documentatie zijn gebruikt, geen benchmark op de persoonlijke Mac en
geen codewijzigingen in GitHub.
