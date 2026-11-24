'use client';

/* Voice mode: talk with your agent. The agent stands in the left quarter of the screen (the right in
   Arabic, the top quarter on a phone) and moves while it listens, thinks and talks with lip-sync; the
   rest of the screen is the live transcript — your words appear as you speak (grey until final), the
   agent's answer appears word by word as it says it. It sends what you said to the chat (`send`), waits
   for the answer in `messages`, speaks it, and listens again. Speech runs on the engines in
   lib/voice/engines.ts — or, when the platform has the realtime engine on (/api/voice/config), on that engine:
   one live session through the voice gateway, the Chief of Staff answering through the bridge in this
   conversation, Kokoro's British voice (RV-05, docs/specs/FRONTIER_FINANCE_REALTIME_VOICE_ENGINE_SPEC_v1.md). */

import type { ChatMessage } from '@/types/chat';
import { MessageBubble } from '@/components/chatPage/MessageBubble';
import { answerOnly } from '@/lib/voice/speakable';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { uiLang } from '@/lib/i18n/lang';
import { convertDollars } from '@/lib/money';
import { usePersonal } from '@/lib/personal/usePersonal';
import { createVoiceEngines, type VoiceError, type VoiceLang } from '@/lib/voice/engines';
import { createMouth } from '@/lib/voice/mouth';
import { useRealtimeVoice, useVoiceConfig } from '@/lib/voice/realtime/useRealtimeVoice';
import { spokenText } from '@/lib/voice/arabic';
import { voiceProfile } from '@/lib/voice/dialect';
import { AgentStage, type StageState } from './AgentStage';
import { MicIcon, MicOffIcon, CaptionsIcon, CloseIcon, SendIcon } from './icons';
import styles from './voice.module.css';

/** a chat message as the voice screen uses it: its text to say, and its chart or rows to show */
export type VoiceMessage = ChatMessage;
type Turn = {
	id: string;
	role: 'user' | 'agent';
	text: string;
	words?: string[];
	spoken?: number;
	visuals?: ChatMessage[];
};

const ANSWER_TIMEOUT_MS = 150_000;

export function VoiceMode({
	open,
	onClose,
	send,
	messages,
	isLoading,
	conversationId,
	onRealtimeAnswer,
}: {
	open: boolean;
	onClose: () => void;
	send: (text: string) => Promise<void>;
	messages: VoiceMessage[];
	isLoading: boolean;
	/** the conversation a realtime call answers in (created on demand) */
	conversationId?: () => Promise<string | undefined>;
	/** a realtime answer was saved in the conversation: the chat reloads it (charts, evidence) */
	onRealtimeAnswer?: () => void;
}) {
	if (!open) return null;
	return (
		<VoiceEngineChoice
			onClose={onClose}
			send={send}
			messages={messages}
			isLoading={isLoading}
			conversationId={conversationId}
			onRealtimeAnswer={onRealtimeAnswer}
		/>
	);
}

/** The realtime engine when the platform has it on (owner, 22 Nov 2026: a natural British voice, Kokoro bf_emma);
    otherwise the browser's own speech. A platform switch (VOICE_ENABLED), never a fallback within a call. */
function VoiceEngineChoice(p: Omit<Parameters<typeof VoiceMode>[0], 'open'>) {
	const cfg = useVoiceConfig();
	if (cfg === undefined) return null;
	if (cfg?.enabled && p.conversationId)
		return (
			<RealtimeVoiceSession
				onClose={p.onClose}
				send={p.send}
				conversationId={p.conversationId}
				onAnswered={p.onRealtimeAnswer}
			/>
		);
	return (
		<VoiceSession
			onClose={p.onClose}
			send={p.send}
			messages={p.messages}
			isLoading={p.isLoading}
		/>
	);
}

const NOTICE_DENIED =
	'The microphone is blocked. Allow it in the browser’s site settings, or type below.';

const REALTIME_NOTICE: Record<string, string> = {
	mic_denied: NOTICE_DENIED,
	engine_unavailable:
		'The voice engine is not running. Type in the chat, or try again in a moment.',
	busy: 'The voice engine is busy with another call. Try again in a moment.',
	disabled: 'Voice is switched off on this platform.',
	grant_rejected: 'The call could not be opened. Close and start it again.',
	disconnected: 'The call was disconnected. Close and start it again.',
	grant_failed: 'The call could not be opened. Try again.',
};

function RealtimeVoiceSession({
	onClose,
	send,
	conversationId,
	onAnswered,
}: {
	onClose: () => void;
	send: (text: string) => Promise<void>;
	conversationId: () => Promise<string | undefined>;
	onAnswered?: () => void;
}) {
	const personal = usePersonal();
	const agent = personal?.agent;
	const name = agent?.name ?? 'Your agent';
	const mouth = useMemo(() => createMouth(), []);
	const rt = useRealtimeVoice({ conversationId, onAnswered, agentName: agent?.name });
	const [captions, setCaptions] = useState(true);
	const [typed, setTyped] = useState('');
	const [seconds, setSeconds] = useState(0);
	useEffect(() => {
		const timer = setInterval(() => setSeconds((x) => x + 1), 1000);
		return () => clearInterval(timer);
	}, []);
	const phase: StageState =
		rt.state === 'speaking'
			? 'speaking'
			: rt.state === 'thinking'
				? 'thinking'
				: rt.state === 'listening' || rt.state === 'user_speaking'
					? 'listening'
					: 'idle';
	// lip-sync from the agent's own voice: the mouth opens with the loudness of what is playing
	useEffect(() => {
		let raf = 0;
		const tick = () => {
			const l = rt.outputLevel();
			mouth.set(
				l > 0.02
					? { open: Math.min(1, l * 1.6), level: l }
					: { viseme: 'rest', open: 0, level: 0 },
			);
			raf = requestAnimationFrame(tick);
		};
		raf = requestAnimationFrame(tick);
		return () => cancelAnimationFrame(raf);
		// rt.outputLevel reads the live session through a ref: one loop for the whole call
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [mouth]);
	const turns: Turn[] = rt.turns.map((t) => {
		const words = t.text.split(/\s+/).filter(Boolean);
		// an answer shows the words already said (captions follow the voice); a cut-off answer shows what was said
		const heard = t.role === 'agent' && !t.interrupted ? (rt.spoken[t.id] ?? 0) : words.length;
		return {
			id: t.id,
			role: t.role,
			text: t.text,
			words,
			spoken: Math.min(words.length, heard),
		};
	});
	return (
		<VoiceScreen
			name={name}
			look={agent?.look}
			phase={phase}
			mouth={mouth}
			turns={turns}
			partial={rt.partial}
			captions={captions}
			onCaptions={() => setCaptions((c) => !c)}
			muted={rt.muted}
			canListen={rt.error !== 'mic_denied'}
			onMute={() => rt.mute(!rt.muted)}
			onClose={onClose}
			onInterrupt={() => phase === 'speaking' && rt.interrupt()}
			noticeText={
				rt.error ? (REALTIME_NOTICE[rt.error] ?? REALTIME_NOTICE.disconnected!) : null
			}
			typed={typed}
			setTyped={setTyped}
			onSubmitTyped={() => {
				const t = typed.trim();
				if (!t) return;
				setTyped('');
				void send(t);
			}}
			seconds={seconds}
			lang={uiLang()}
			voiceLabel="British English"
		/>
	);
}

function VoiceSession({
	onClose,
	send,
	messages,
	isLoading,
}: Omit<Parameters<typeof VoiceMode>[0], 'open'>) {
	const personal = usePersonal();
	// the agent's dialect and voice follow its figure (or the reader's choice)
	const voice = useMemo(
		() => voiceProfile(personal?.agent?.look, personal?.settings),
		[personal],
	);
	const agent = personal?.agent;
	const name = agent?.name ?? 'Your agent';
	const lang: VoiceLang = uiLang();
	const engines = useMemo(() => createVoiceEngines(), []);
	const mouth = useMemo(() => createMouth(), []);
	const [phase, setPhase] = useState<StageState>('idle');
	const [turns, setTurns] = useState<Turn[]>([]);
	const [partial, setPartial] = useState('');
	const [muted, setMuted] = useState(!engines.input.supported);
	const [captions, setCaptions] = useState(true);
	const [notice, setNotice] = useState<string | null>(
		engines.input.supported ? null : 'unsupported',
	);
	const [typed, setTyped] = useState('');
	const [seconds, setSeconds] = useState(0);

	const live = useRef({ messages, isLoading, muted, phase, closed: false, voice });
	useEffect(() => {
		live.current.voice = voice;
		live.current.messages = messages;
		live.current.isLoading = isLoading;
		live.current.muted = muted;
		live.current.phase = phase;
	});
	const waiting = useRef<{ before: Set<string>; since: number } | null>(null);

	// ---- speaking -----------------------------------------------------------------------------
	const listenRef = useRef<() => void>(() => undefined);
	const say = useCallback(
		async (raw: string, then: 'listen' | 'idle' = 'listen', visuals?: ChatMessage[]) => {
			const money = personal?.money;
			let text = await spokenText(money ? convertDollars(raw, money) : raw, lang, {
				dialect: live.current.voice.dialect,
				gender: live.current.voice.gender,
			});
			if (live.current.closed) return;
			if (!text)
				text =
					lang === 'ar'
						? 'وضعت النتيجة على الشاشة.'
						: 'I have put the result on the screen.';
			const words = text.split(/\s+/).filter(Boolean);
			const id = `a${Date.now()}`;
			setTurns((t) => [...t, { id, role: 'agent', text, words, spoken: 0, visuals }]);
			setPhase('speaking');
			if (!engines.output.supported) {
				setTurns((t) => t.map((x) => (x.id === id ? { ...x, spoken: words.length } : x)));
				setPhase(then === 'listen' ? 'listening' : 'idle');
				if (then === 'listen') listenRef.current();
				return;
			}
			engines.output.speak(words.join(' '), lang, {
				voice: { locale: live.current.voice.locale, gender: live.current.voice.gender },
				onWord: (i) =>
					setTurns((t) =>
						t.map((x) =>
							x.id === id ? { ...x, spoken: Math.max(x.spoken ?? 0, i + 1) } : x,
						),
					),
				onViseme: (v, o) => mouth.set({ viseme: v, open: o }),
				onEnd: () => {
					mouth.set({ viseme: 'rest', open: 0 });
					setTurns((t) =>
						t.map((x) => (x.id === id ? { ...x, spoken: words.length } : x)),
					);
					if (live.current.closed) return;
					if (then === 'listen' && !live.current.muted) listenRef.current();
					else setPhase('idle');
				},
				onError: () => {
					mouth.set({ viseme: 'rest', open: 0 });
					setTurns((t) =>
						t.map((x) => (x.id === id ? { ...x, spoken: words.length } : x)),
					);
					setPhase('idle');
				},
			});
		},
		[engines, lang, mouth, personal],
	);

	const sayRef = useRef(say);
	useEffect(() => {
		sayRef.current = say;
	}, [say]);

	// ---- asking ---------------------------------------------------------------------------------
	const ask = useCallback(
		async (text: string) => {
			const t = text.trim();
			if (!t) return;
			setTurns((x) => [...x, { id: `u${Date.now()}`, role: 'user', text: t }]);
			setPartial('');
			setPhase('thinking');
			const w = {
				before: new Set(
					live.current.messages.filter((m) => m.role !== 'user').map((m) => m.id),
				),
				since: Date.now(),
			};
			waiting.current = w;
			// no answer in time: say so and listen again
			setTimeout(() => {
				if (waiting.current !== w || live.current.closed) return;
				waiting.current = null;
				void sayRef.current(
					lang === 'ar'
						? 'استغرق الأمر وقتًا طويلًا. حاول مرة أخرى.'
						: 'That took too long. Please ask again.',
				);
			}, ANSWER_TIMEOUT_MS);
			try {
				await send(t);
			} catch {
				waiting.current = null;
				setNotice('send');
				setPhase('idle');
			}
		},
		[send, lang],
	);

	// ---- listening ------------------------------------------------------------------------------
	const listen = useCallback(() => {
		if (live.current.closed || live.current.muted || !engines.input.supported) {
			setPhase('idle');
			return;
		}
		setPhase('listening');
		engines.input.start(lang, {
			locale: live.current.voice.locale,
			onPartial: (t) => setPartial(t),
			onLevel: (l) => mouth.set({ level: l }),
			onFinal: (t) => {
				mouth.set({ level: 0 });
				if (live.current.closed) return;
				if (t) void ask(t);
				else if (!live.current.muted && live.current.phase === 'listening')
					setTimeout(() => listenRef.current(), 250);
			},
			onError: (e: VoiceError) => {
				if (e.code === 'no-speech') return;
				setNotice(e.code);
				if (
					e.code === 'unavailable' ||
					e.code === 'unsupported' ||
					e.code === 'denied' ||
					e.code === 'audio'
				)
					setMuted(true);
				setPhase('idle');
			},
		});
	}, [ask, engines, lang, mouth]);
	useEffect(() => {
		listenRef.current = listen;
	}, [listen]);

	// the answer arrived: speak every new assistant message of this turn, once the chat has finished
	useEffect(() => {
		const w = waiting.current;
		if (!w || isLoading) return;
		const fresh = messages.filter((m) => m.role !== 'user' && !w.before.has(m.id));
		if (!fresh.length) return;
		waiting.current = null;
		// say the answer, not how it was found; show its chart or key figures in the transcript
		const text = fresh.map((m) => answerOnly(m.content)).join('\n');
		const visuals = fresh.filter(
			(m) => /```(?:chart|chart-carousel)\b/.test(m.content) || !!m.sqlResponse,
		);
		const t = setTimeout(() => void say(text, 'listen', visuals), 0);
		return () => clearTimeout(t);
	}, [messages, isLoading, say]);

	// open: start the clock; close: stop everything
	useEffect(() => {
		live.current.closed = false;
		const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
		const { input, output } = engines;
		const state = live.current;
		return () => {
			state.closed = true;
			clearInterval(timer);
			output.cancel();
			input.stop();
		};
	}, [engines]);

	// greet once the agent's name is known (or after a moment without it), then listen
	const greeted = useRef(false);
	const [waited, setWaited] = useState(false);
	useEffect(() => {
		const t = setTimeout(() => setWaited(true), 1500);
		return () => clearTimeout(t);
	}, []);
	useEffect(() => {
		if (greeted.current || (!personal && !waited)) return;
		greeted.current = true;
		const who = personal?.agent?.name;
		const greet =
			lang === 'ar'
				? `مرحبًا${who ? `، أنا ${who}` : ''}. ماذا تريد أن تعرف عن المحفظة؟`
				: `Hi${who ? `, I'm ${who}` : ''}. What would you like to know about the portfolio?`;
		const t = setTimeout(() => void say(greet, engines.input.supported ? 'listen' : 'idle'), 0);
		return () => clearTimeout(t);
	}, [personal, waited, lang, say, engines]);

	const interrupt = () => {
		if (phase !== 'speaking') return;
		engines.output.cancel();
		mouth.set({ viseme: 'rest', open: 0 });
		setTurns((t) =>
			t.map((x) => (x.role === 'agent' && x.words ? { ...x, spoken: x.words.length } : x)),
		);
		listen();
	};
	const toggleMute = () => {
		if (!engines.input.supported) return;
		if (muted) {
			setMuted(false);
			live.current.muted = false;
			setNotice(null);
			if (phase === 'idle') listen();
		} else {
			setMuted(true);
			live.current.muted = true;
			engines.input.stop();
			setPartial('');
			if (phase === 'listening') setPhase('idle');
		}
	};
	const submitTyped = () => {
		const t = typed.trim();
		if (!t || phase === 'thinking') return;
		setTyped('');
		engines.input.stop();
		engines.output.cancel();
		void ask(t);
	};

	return (
		<VoiceScreen
			name={name}
			look={agent?.look}
			phase={phase}
			mouth={mouth}
			turns={turns}
			partial={partial}
			captions={captions}
			onCaptions={() => setCaptions((c) => !c)}
			muted={muted}
			canListen={engines.input.supported}
			onMute={toggleMute}
			onClose={onClose}
			onInterrupt={interrupt}
			noticeText={notice ? (NOTICE[notice] ?? NOTICE.other) : null}
			typed={typed}
			setTyped={setTyped}
			onSubmitTyped={submitTyped}
			seconds={seconds}
			lang={lang}
			voiceLabel={voice.label}
		/>
	);
}

type ScreenProps = {
	name: string;
	look: Parameters<typeof AgentStage>[0]['look'];
	phase: StageState;
	mouth: ReturnType<typeof createMouth>;
	turns: Turn[];
	partial: string;
	captions: boolean;
	onCaptions: () => void;
	muted: boolean;
	canListen: boolean;
	onMute: () => void;
	onClose: () => void;
	onInterrupt: () => void;
	noticeText: string | null;
	typed: string;
	setTyped: (t: string) => void;
	onSubmitTyped: () => void;
	seconds: number;
	lang: VoiceLang;
	voiceLabel: string;
};

/** The voice screen itself, the same for both engines: the agent, the live transcript, the controls. */
function VoiceScreen({
	name,
	look,
	phase,
	mouth,
	turns,
	partial,
	captions,
	onCaptions,
	muted,
	canListen,
	onMute,
	onClose,
	onInterrupt,
	noticeText,
	typed,
	setTyped,
	onSubmitTyped,
	seconds,
	lang,
	voiceLabel,
}: ScreenProps) {
	const transcriptRef = useRef<HTMLDivElement>(null);
	useEffect(() => {
		transcriptRef.current?.scrollTo({
			top: transcriptRef.current.scrollHeight,
			behavior: 'smooth',
		});
	}, [turns, partial]);
	useEffect(() => {
		const onKey = (e: KeyboardEvent) => {
			if (e.key === 'Escape') onClose();
		};
		window.addEventListener('keydown', onKey);
		return () => window.removeEventListener('keydown', onKey);
	}, [onClose]);
	const mm = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;

	return (
		<div
			className={styles.voice}
			role="dialog"
			aria-modal="true"
			aria-label={`Voice conversation with ${name}`}
		>
			<aside
				className={styles.stageCol}
				onClick={onInterrupt}
				title={phase === 'speaking' ? 'Tap to interrupt' : undefined}
			>
				<AgentStage look={look} name={name} state={phase} mouth={mouth} />
			</aside>
			<section className={styles.talk}>
				<header className={styles.talkHead}>
					<span className={styles.live}>
						<span className={styles.liveDot} aria-hidden /> Voice
					</span>
					<span className={styles.timer} aria-label="Duration">
						{mm}
					</span>
					{lang === 'ar' && <span className={styles.timer}>{voiceLabel}</span>}
					<button
						type="button"
						className={styles.iconBtn}
						onClick={onClose}
						aria-label="End voice conversation"
					>
						<CloseIcon />
					</button>
				</header>
				<div ref={transcriptRef} className={styles.transcript} aria-live="polite">
					{captions ? (
						<>
							{turns.map((t) =>
								t.role === 'user' ? (
									<p key={t.id} className={styles.you} data-no-translate>
										{t.text}
									</p>
								) : (
									<div key={t.id}>
										<p className={styles.agentLine} data-no-translate>
											{(t.words ?? []).slice(0, t.spoken ?? 0).join(' ')}
											{(t.spoken ?? 0) < (t.words?.length ?? 0) && (
												<span className={styles.caret} aria-hidden />
											)}
										</p>
										{t.visuals?.map((v) => (
											<div key={v.id} className={styles.visual}>
												<MessageBubble message={{ ...v, live: false }} />
											</div>
										))}
									</div>
								),
							)}
							{partial && (
								<p className={`${styles.you} ${styles.interim}`} data-no-translate>
									{partial}
								</p>
							)}
							{phase === 'thinking' && (
								<p className={styles.thinking}>
									<span />
									<span />
									<span />
								</p>
							)}
						</>
					) : (
						<p className={styles.captionsOff}>Captions are off.</p>
					)}
				</div>
				{noticeText && (
					<p className={styles.notice} role="alert">
						{noticeText}
					</p>
				)}
				{(muted || !canListen) && (
					<form
						className={styles.typeRow}
						onSubmit={(e) => {
							e.preventDefault();
							onSubmitTyped();
						}}
					>
						<input
							value={typed}
							onChange={(e) => setTyped(e.target.value)}
							placeholder={`Type to ${name}…`}
							aria-label={`Type to ${name}`}
						/>
						<button
							type="submit"
							className={styles.sendBtn}
							disabled={!typed.trim() || phase === 'thinking'}
							aria-label="Send"
						>
							<SendIcon />
						</button>
					</form>
				)}
				<footer className={styles.controls}>
					<button
						type="button"
						className={muted ? `${styles.ctl} ${styles.ctlOff}` : styles.ctl}
						onClick={onMute}
						aria-pressed={muted}
						disabled={!canListen}
						aria-label={muted ? 'Unmute microphone' : 'Mute microphone'}
					>
						<span>{muted ? <MicOffIcon /> : <MicIcon />}</span>
						<small>{muted ? 'Unmute' : 'Mute'}</small>
					</button>
					<button
						type="button"
						className={captions ? `${styles.ctl} ${styles.ctlOn}` : styles.ctl}
						onClick={onCaptions}
						aria-pressed={captions}
						aria-label={captions ? 'Hide captions' : 'Show captions'}
					>
						<span>
							<CaptionsIcon />
						</span>
						<small>Captions</small>
					</button>
					<button
						type="button"
						className={`${styles.ctl} ${styles.ctlEnd}`}
						onClick={onClose}
						aria-label="End voice conversation"
					>
						<span>
							<CloseIcon />
						</span>
						<small>End</small>
					</button>
				</footer>
				<p className={styles.hint}>
					{phase === 'speaking'
						? 'Tap the agent to interrupt · Esc to end'
						: phase === 'listening'
							? 'Speak naturally — I send it when you pause'
							: 'Esc to end'}
				</p>
			</section>
		</div>
	);
}

const NOTICE: Record<string, string> = {
	unsupported:
		'Speech recognition is not available in this browser. Type below — your agent still answers out loud. (Chrome, Edge and Safari support speaking.)',
	unavailable:
		'This browser has no speech service. Type below — your agent still answers out loud — or open the app in Chrome, Edge or Safari.',
	denied: NOTICE_DENIED,
	audio: 'No microphone was found. Type below instead.',
	send: 'Your question could not be sent. Try again.',
	other: 'Listening stopped. Unmute to try again, or type below.',
};
