'use client';

/* The call notch (owner, 19 Nov 2026): a black notch on the right edge of every screen, a third of the way down. On
   hover it opens and shows one green call button; in a call it holds mute, pause and hang up; a call talks with the Chief of Staff by voice while the screen
   stays as it is. With every sentence the agent is given what the person sees (the page, an open pop-up) as context
   that is not stored as their words, and the call is one conversation in Chat, kept with its turns.
   In a call (owner, 19 Nov 2026, after an "AI Assistant" reference): the notch becomes a warm orange-to-magenta tile
   whose edges fade into the page; on top only the Chief of Staff's photo, then at most a few lines of the live
   transcript (the Chief of Staff on the left, the person on the right), and above the microphone a wave that moves
   with the microphone's own sound. */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { chatService } from '@core/services/chat';
import { conversationService } from '@core/services/conversations';
import { createVoiceEngines } from '@lib/voice/engines';
import { primeVoiceAudio } from '@lib/voice/realtime/audio';
import { createVoiceSession } from '@lib/voice/realtime/session';
import type { VoiceSessionController } from '@lib/voice/realtime/types';
import { useVoiceConfig } from '@lib/voice/realtime/useRealtimeVoice';
import { answerOnly } from '@lib/voice/speakable';
import { uiLang } from '@lib/i18n/lang';
import { usePersonal } from '@lib/personal/usePersonal';
import { AgentAvatar, DEFAULT_AGENT_LOOK, type AgentLook } from '@components/personal/agents';
import { MicIcon, MicOffIcon } from './icons';
import { plainError } from '@lib/failText';

type Phase = 'idle' | 'connecting' | 'listening' | 'thinking' | 'speaking';

const SCREEN_LIMIT = 6000;

/** Why a realtime call is not hearing or answering, said in the call itself (never a silent "Listening"). */
const REALTIME_NOTE: Record<string, string> = {
	mic_denied:
		'The microphone is blocked. Allow it in the browser’s site settings and call again.',
	engine_unavailable: 'The voice engine is not running. Try again in a moment.',
	busy: 'The voice engine is busy with another call. Try again in a moment.',
	disabled: 'Voice is switched off on this platform.',
	grant_rejected: 'The call could not be opened. Hang up and call again.',
	grant_failed: 'The call could not be opened. Try again.',
	disconnected: 'The call was disconnected. Hang up and call again.',
};

/** What the person sees: the address, the open pop-up (if any) and the page's visible text, without the notch. */
function screenContext(): string {
	const dialog = document.querySelector<HTMLElement>('[role="dialog"]:not([data-call-notch] *)');
	const page = document.querySelector<HTMLElement>('main') ?? document.body;
	const text = (el: HTMLElement | null) =>
		(el?.innerText ?? '')
			.replace(/[ \t]+/g, ' ')
			.replace(/\n{2,}/g, '\n')
			.trim();
	const parts = [
		`What the person sees on screen right now (page ${location.pathname}${location.search}, "${document.title}").`,
		dialog ? `Open pop-up:\n${text(dialog).slice(0, SCREEN_LIMIT / 2)}` : '',
		`Page:\n${text(page).slice(0, dialog ? SCREEN_LIMIT / 2 : SCREEN_LIMIT)}`,
		'This is a spoken call: answer briefly, in a few spoken sentences, without tables or markdown.',
	];
	return parts.filter(Boolean).join('\n\n');
}

const PhoneIcon = () => (
	<svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor" aria-hidden="true">
		<path d="M6.6 10.8a15.1 15.1 0 0 0 6.6 6.6l2.2-2.2a1 1 0 0 1 1-.25c1.1.37 2.3.57 3.6.57a1 1 0 0 1 1 1V20a1 1 0 0 1-1 1A17 17 0 0 1 3 4a1 1 0 0 1 1-1h3.5a1 1 0 0 1 1 1c0 1.25.2 2.45.57 3.57a1 1 0 0 1-.25 1L6.6 10.8Z" />
	</svg>
);

const PauseIcon = () => (
	<svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true">
		<rect x="6" y="5" width="4" height="14" rx="1" />
		<rect x="14" y="5" width="4" height="14" rx="1" />
	</svg>
);
const PlayIcon = () => (
	<svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true">
		<path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.4-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5Z" />
	</svg>
);

// the reference's warm gradient (owner, 19 Nov 2026): peach top-left, bright orange, a saturated magenta that holds the
// lower half, and a coral-red corner bottom-right
const WARM =
	'bg-[radial-gradient(60%_40%_at_15%_0%,#fdc796_0%,transparent_70%),radial-gradient(60%_45%_at_100%_100%,#f2453b_0%,transparent_70%),radial-gradient(75%_55%_at_55%_70%,#e23fc9_0%,transparent_75%),linear-gradient(160deg,#f9bd86_0%,#f8964f_30%,#ef6a8f_52%,#dc49c8_72%,#ef5b6e_100%)]';

const BARS = 64;

/** A wave of bars that moves with the microphone (its own analyser on the same microphone the speech engine uses);
 *  flat when the microphone is off, a slow breath while the Chief of Staff speaks. */
const MicWave = ({
	on,
	speaking,
	level,
}: {
	on: boolean;
	speaking: boolean;
	/** the realtime call's own microphone level: no second capture of the microphone (spec RV-ACC-06) */
	level?: () => number;
}) => {
	const bars = useRef<(HTMLSpanElement | null)[]>([]);
	useEffect(() => {
		let raf = 0;
		let stream: MediaStream | null = null;
		let ctx: AudioContext | null = null;
		let analyser: AnalyserNode | null = null;
		let stopped = false;
		const data = new Uint8Array(64);
		const draw = (t: number) => {
			if (analyser) analyser.getByteFrequencyData(data);
			bars.current.forEach((b, i) => {
				if (!b) return;
				// mirror the spectrum around the middle, so the wave is loudest in its centre
				const k = Math.abs(i - (BARS - 1) / 2) / (BARS / 2);
				const bin = Math.min(data.length - 1, Math.floor(k * 24) + 2);
				const mic = level
					? on
						? Math.min(1, level() * 6 * (1 - k * 0.6))
						: 0
					: analyser
						? data[bin] / 255
						: 0;
				const breath = speaking ? 0.18 + 0.14 * Math.sin(t / 260 + i * 0.55) : 0;
				const h = Math.max(
					0.06,
					Math.min(1, Math.max(mic * 1.35, breath)) * (1 - k * 0.55),
				);
				b.style.transform = `scaleY(${h})`;
			});
			raf = requestAnimationFrame(draw);
		};
		if (on && !level && navigator.mediaDevices?.getUserMedia) {
			navigator.mediaDevices
				.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
				.then((s) => {
					if (stopped) return s.getTracks().forEach((x) => x.stop());
					stream = s;
					ctx = new AudioContext();
					analyser = ctx.createAnalyser();
					analyser.fftSize = 128;
					analyser.smoothingTimeConstant = 0.72;
					ctx.createMediaStreamSource(s).connect(analyser);
				})
				.catch(() => {});
		}
		raf = requestAnimationFrame(draw);
		return () => {
			stopped = true;
			cancelAnimationFrame(raf);
			stream?.getTracks().forEach((x) => x.stop());
			void ctx?.close();
		};
	}, [on, speaking, level]);
	return (
		<div className="relative flex h-16 w-full items-center justify-center" aria-hidden="true">
			{/* the frosted oval behind the loudest part of the wave */}
			<span className="absolute top-1/2 left-[58%] h-14 w-[46%] -translate-x-1/2 -translate-y-1/2 rounded-full bg-white/20 backdrop-blur-md" />
			<div className="relative flex h-full w-full items-center justify-center gap-[2px]">
				{Array.from({ length: BARS }, (_, i) => (
					<span
						key={i}
						ref={(el) => {
							bars.current[i] = el;
						}}
						// the lines fade towards the left, as in the reference
						style={{ opacity: 0.25 + 0.75 * Math.min(1, (i + 4) / (BARS * 0.75)) }}
						className="h-full w-px origin-center scale-y-[0.06] rounded-full bg-white transition-transform duration-75"
					/>
				))}
			</div>
		</div>
	);
};

/** The Chief of Staff as a moving 3D figure (owner, 19 Nov 2026): the whole figure floats, turns a little about its
 *  own axis and leans towards the pointer; while it speaks it breathes deeper. Its shadow on the tile follows. */
const Figure3D = ({ look, speaking }: { look: AgentLook; speaking: boolean }) => {
	const body = useRef<HTMLDivElement | null>(null);
	const shadow = useRef<HTMLSpanElement | null>(null);
	const lean = useRef({ x: 0, y: 0 });
	useEffect(() => {
		const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
		let raf = 0;
		const tick = (t: number) => {
			const turn = still ? 0 : Math.sin(t / 1700) * 14 + lean.current.x * 10;
			const tilt = still ? 0 : Math.sin(t / 2300) * 4 - lean.current.y * 6;
			const lift = still ? 0 : Math.sin(t / 950) * 5;
			const breath = still
				? 1
				: 1 + (speaking ? 0.035 : 0.012) * Math.sin(t / (speaking ? 180 : 700));
			if (body.current)
				body.current.style.transform = `translateY(${-lift}px) rotateY(${turn}deg) rotateX(${tilt}deg) scale(${breath})`;
			if (shadow.current) shadow.current.style.transform = `scaleX(${1 - lift / 40})`;
			raf = requestAnimationFrame(tick);
		};
		raf = requestAnimationFrame(tick);
		return () => cancelAnimationFrame(raf);
	}, [speaking]);
	return (
		<div
			className="relative mx-auto flex h-[150px] w-[150px] flex-col items-center [perspective:600px]"
			onPointerMove={(e) => {
				const r = e.currentTarget.getBoundingClientRect();
				lean.current = {
					x: (e.clientX - r.left) / r.width - 0.5,
					y: (e.clientY - r.top) / r.height - 0.5,
				};
			}}
			onPointerLeave={() => (lean.current = { x: 0, y: 0 })}
		>
			<div
				ref={body}
				className="[transform-style:preserve-3d] drop-shadow-[0_14px_18px_rgba(110,30,70,0.35)] will-change-transform"
			>
				<AgentAvatar look={look} size={136} whole />
			</div>
			<span
				ref={shadow}
				aria-hidden="true"
				className="-mt-2 h-3 w-20 rounded-full bg-[rgba(90,20,60,0.28)] blur-md"
			/>
		</div>
	);
};

const LABEL: Record<Phase, string> = {
	idle: '',
	connecting: 'Calling…',
	listening: 'Listening',
	thinking: 'Thinking',
	speaking: 'Speaking',
};

export const CallNotch = () => {
	const engines = useMemo(
		() => (typeof window === 'undefined' ? null : createVoiceEngines()),
		[],
	);
	const [hover, setHover] = useState(false);
	const [phase, setPhase] = useState<Phase>('idle');
	const [note, setNote] = useState<string | null>(null);
	// the live transcript: the last thing each side said (the person's words as they come)
	const [said, setSaid] = useState<{ agent: string; me: string }>({ agent: '', me: '' });
	const personal = usePersonal();
	const agentName = useRef<string | undefined>(undefined);
	useEffect(() => {
		agentName.current = personal?.agent?.name;
	}, [personal]);
	const live = useRef(false);
	const convId = useRef<string | null>(null);
	const run = useRef<AbortController | null>(null);
	const muted = useRef(false);
	const paused = useRef(false);
	const [hold, setHold] = useState<{ muted: boolean; paused: boolean }>({
		muted: false,
		paused: false,
	});
	// the realtime engine (RV-05) when the platform has it on: one session, the Chief of Staff through the bridge
	const voiceCfg = useVoiceConfig();
	const rt = useRef<VoiceSessionController | null>(null);
	const rtResponse = useRef<string | null>(null);
	const [rtLive, setRtLive] = useState(false);
	// how many words of the current answer have been heard: the notch shows them as she says them
	const [heard, setHeard] = useState(Number.MAX_SAFE_INTEGER);
	useEffect(() => {
		if (!rtLive) return;
		let raf = 0;
		const tick = () => {
			const rid = rtResponse.current;
			const n = rid && rt.current ? rt.current.spokenWords(rid) : Number.MAX_SAFE_INTEGER;
			setHeard((h) => (h === n ? h : n));
			raf = requestAnimationFrame(tick);
		};
		raf = requestAnimationFrame(tick);
		return () => cancelAnimationFrame(raf);
	}, [rtLive]);
	const rtLevel = useCallback(() => rt.current?.level() ?? 0, []);

	const end = useCallback(() => {
		live.current = false;
		const session = rt.current;
		rt.current = null;
		setRtLive(false);
		if (session) void session.close();
		run.current?.abort();
		engines?.input.stop();
		engines?.output.cancel();
		setPhase('idle');
	}, [engines]);

	// the loop listens again after each turn, through a ref (a callback cannot name itself)
	const listenRef = useRef<() => void>(() => {});
	const again = () => listenRef.current();
	const listen = useCallback(() => {
		if (!engines || !live.current) return;
		// muted or paused: the call stays open and nobody is listened to until it is switched back
		if (muted.current || paused.current) return;
		setPhase('listening');
		engines.input.start(uiLang(), {
			onPartial: (text) => setSaid((x) => ({ ...x, me: text })),
			onFinal: async (heard) => {
				const question = heard.trim();
				if (question) setSaid((x) => ({ ...x, me: question }));
				if (!live.current) return;
				if (!question) return again();
				setPhase('thinking');
				// the call becomes a conversation in Chat at its first sentence (a call that never got one leaves none)
				if (!convId.current) {
					try {
						const at = new Date().toLocaleString(undefined, {
							dateStyle: 'medium',
							timeStyle: 'short',
						});
						convId.current = (
							await conversationService.create(`Call with Chief of Staff · ${at}`)
						).id;
					} catch {
						setNote('The call could not be saved to Chat.');
						return end();
					}
				}
				if (!live.current) return;
				let answer = '';
				run.current = chatService.streamChat(
					{ question, conversationId: convId.current, evidence: screenContext() },
					{
						onStep: () => {},
						onResult: (e) => {
							answer = answerOnly(e.answer.response ?? '');
						},
						onError: (e) => {
							setNote(plainError(e));
							again();
						},
						onDone: () => {
							if (!live.current) return;
							if (!answer) return again();
							setPhase('speaking');
							setSaid((x) => ({ ...x, agent: answer }));
							engines.output.speak(answer, uiLang(), {
								onEnd: () => again(),
								onError: () => again(),
							});
						},
					},
				);
			},
			onError: (e) => {
				if (!live.current) return;
				if (e.code === 'no-speech') return again();
				setNote(plainError(e));
				end();
			},
		});
	}, [engines, end]);
	useEffect(() => {
		listenRef.current = listen;
	}, [listen]);

	const callRealtime = useCallback(async () => {
		setNote(null);
		setPhase('connecting');
		live.current = true;
		muted.current = paused.current = false;
		setHold({ muted: false, paused: false });
		setSaid({ agent: '', me: '' });
		const at = new Date().toLocaleString(undefined, {
			dateStyle: 'medium',
			timeStyle: 'short',
		});
		try {
			convId.current = (
				await conversationService.create(`Call with Chief of Staff · ${at}`)
			).id;
		} catch {
			setNote('The call could not be saved to Chat.');
			setPhase('idle');
			live.current = false;
			return;
		}
		const session = createVoiceSession();
		rt.current = session;
		setRtLive(true);
		session.onEvent((e) => {
			if (rt.current !== session) return;
			switch (e.type) {
				case 'session.state':
					if (e.state === 'connecting') setPhase('connecting');
					else if (e.state === 'listening' || e.state === 'user_speaking')
						setPhase('listening');
					else if (e.state === 'thinking') setPhase('thinking');
					else if (e.state === 'speaking') setPhase('speaking');
					break;
				case 'user.transcript.partial':
					setSaid((x) => ({ ...x, me: e.replace ? e.text : x.me + e.text }));
					break;
				case 'user.transcript.final':
					setSaid((x) => ({ ...x, me: e.text }));
					break;
				case 'assistant.transcript.delta':
					setSaid((x) => ({
						...x,
						agent: rtResponse.current === e.responseId ? x.agent + e.text : e.text,
					}));
					rtResponse.current = e.responseId;
					break;
				case 'assistant.transcript.final':
					setSaid((x) => ({ ...x, agent: e.text }));
					break;
				case 'error':
					setNote(REALTIME_NOTE[e.code] ?? REALTIME_NOTE.disconnected!);
					break;
			}
		});
		await session
			.connect(convId.current, {
				evidence: screenContext(),
				agentName: agentName.current,
			})
			.catch(() => undefined);
	}, []);

	const call = useCallback(() => {
		if (voiceCfg?.enabled) {
			primeVoiceAudio(); // in the click itself, or the browser keeps the call's audio suspended
			void callRealtime();
			return;
		}
		if (!engines?.input.supported) {
			setNote('Voice is not available in this browser.');
			return;
		}
		setNote(null);
		setPhase('connecting');
		live.current = true;
		convId.current = null;
		muted.current = false;
		paused.current = false;
		setHold({ muted: false, paused: false });
		setSaid({ agent: '', me: '' });
		listen();
	}, [engines, listen, voiceCfg, callRealtime]);

	/** Mute: the microphone is off; an answer being said is still heard. */
	const toggleMute = () => {
		muted.current = !muted.current;
		setHold((h) => ({ ...h, muted: muted.current }));
		if (rt.current) return rt.current.mute(muted.current);
		if (muted.current) engines?.input.stop();
		else if (phase !== 'speaking' && phase !== 'thinking') listen();
	};
	/** Pause: the call holds — not listening, not speaking — until it is resumed. */
	const togglePause = () => {
		paused.current = !paused.current;
		setHold((h) => ({ ...h, paused: paused.current }));
		if (rt.current) return rt.current.pause(paused.current);
		if (paused.current) {
			engines?.input.stop();
			engines?.output.cancel();
		} else listen();
	};

	useEffect(() => end, [end]);

	const inCall = phase !== 'idle';
	const open = hover || inCall;
	const status = hold.paused
		? 'Paused'
		: hold.muted && phase === 'listening'
			? 'Muted'
			: LABEL[phase];

	const name = personal?.agent?.name ?? 'Chief of Staff';
	// small round glass buttons on the tile (frosted, white edge, white icon)
	// frosted glass discs, as in the reference: nearly clear, a strong blur, a bright rim with a faint blue-violet
	// edge underneath and a highlight top-left
	const frost =
		'border border-white/60 bg-white/[0.14] backdrop-blur-xl backdrop-saturate-150 shadow-[inset_1px_1px_1.5px_rgba(255,255,255,0.95),inset_-1px_-1px_2px_rgba(150,170,255,0.5),0_10px_24px_-10px_rgba(90,20,60,0.35)]';
	const glass = `flex h-11 w-11 items-center justify-center rounded-full ${frost} text-white transition-[transform,background-color] duration-300 ease-[var(--ios-spring)] hover:-translate-y-0.5 hover:scale-105 hover:bg-white/25 focus-visible:outline-2 focus-visible:outline-white`;
	return (
		<>
			{/* the notch: a slim tab in the warm gradient on the right edge, a third down the screen; it opens to the left
			    on hover with one call button, and gives way to the call tile in a call */}
			{!inCall && (
				<div
					data-call-notch
					className="pointer-events-none fixed top-[33vh] right-0 z-[70] flex"
				>
					<div
						onMouseEnter={() => setHover(true)}
						onMouseLeave={() => setHover(false)}
						onFocus={() => setHover(true)}
						onBlur={() => setHover(false)}
						className="pointer-events-auto py-2 pl-2"
					>
						<div
							className={`${WARM} flex items-center justify-center overflow-hidden shadow-[0_18px_40px_-18px_rgba(220,73,200,0.6)] transition-all duration-500 ease-[var(--ios-spring)] [corner-shape:squircle] ${
								open
									? 'h-[96px] w-[76px] rounded-l-[30px]'
									: 'h-[120px] w-[9px] rounded-l-[10px]'
							}`}
						>
							{open && (
								<button
									type="button"
									onClick={call}
									aria-label={`Call your ${name}`}
									title={note ?? `Call your ${name}`}
									className={`${glass} h-12 w-12`}
								>
									<PhoneIcon />
								</button>
							)}
						</div>
					</div>
				</div>
			)}
			{inCall && (
				// the call tile (owner's reference, 19 Nov 2026): a free-standing rounded card with clean edges and a soft
				// shadow, the transcript as a large two-tone headline, a fine wave over a frosted oval, the orange
				// microphone orb bottom-right
				<section
					data-call-notch
					aria-label={`Call with ${name}`}
					className={`${WARM} group fixed top-1/2 right-[clamp(16px,2.4vw,40px)] z-[70] flex h-[min(540px,calc(var(--ff-dvh,100dvh)-48px))] w-[min(380px,calc(100vw-32px))] -translate-y-1/2 flex-col overflow-hidden rounded-[56px] p-8 text-white shadow-[0_40px_80px_-30px_rgba(150,40,110,0.55),0_12px_30px_-12px_rgba(240,110,60,0.35)] [corner-shape:squircle]`}
				>
					{/* a fine even grain over the colour */}
					<span
						aria-hidden="true"
						className="pointer-events-none absolute inset-0 bg-[url('data:image/svg+xml;utf8,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%22140%22 height=%22140%22><filter id=%22n%22><feTurbulence type=%22fractalNoise%22 baseFrequency=%220.9%22 numOctaves=%222%22 stitchTiles=%22stitch%22/></filter><rect width=%22100%25%22 height=%22100%25%22 filter=%22url(%23n)%22 opacity=%220.5%22/></svg>')] opacity-[0.18] mix-blend-overlay"
					/>
					{/* the label line: the Chief of Staff's photo and name, the status; a glass arrow to the call in Chat */}
					<header className="relative flex items-start justify-between drop-shadow-[0_1px_2px_rgba(150,60,20,0.35)]">
						<div className="flex items-center gap-2.5">
							<span className="flex flex-col leading-tight">
								<span className="text-[15px] font-semibold tracking-[-0.01em]">
									{name}
								</span>
								<span
									className={`mt-1 w-fit rounded-full ${frost} px-2.5 py-[2px] text-[11.5px] font-medium text-white [text-shadow:0_1px_2px_rgba(140,50,20,0.45)]`}
									aria-live="polite"
								>
									{status}
								</span>
							</span>
						</div>
						<a
							href="/chat"
							aria-label="Open the call in Chat"
							title="Open the call in Chat"
							className={glass}
						>
							<span className="text-[17px] leading-none">↗</span>
						</a>
					</header>
					<div className="relative mt-3">
						<Figure3D
							look={personal?.agent?.look ?? DEFAULT_AGENT_LOOK}
							speaking={phase === 'speaking' && !hold.paused}
						/>
					</div>
					{/* the live transcript as the headline: the Chief of Staff's last words soft on the left, the person's
					    bright on the right; a few lines at most */}
					<div className="relative my-auto flex flex-col gap-2 pb-4 text-[clamp(20px,1.9vw,26px)] leading-[1.15] font-medium tracking-[-0.02em]">
						{said.agent ? (
							<p className="line-clamp-2 max-w-[92%] self-start text-left text-white/55">
								{rtLive
									? said.agent.split(/\s+/).slice(0, heard).join(' ')
									: said.agent}
							</p>
						) : null}
						{said.me ? (
							<p className="line-clamp-2 max-w-[92%] self-end bg-[linear-gradient(90deg,#fff7e6,#ffffff_45%,#ffe4f4)] bg-clip-text text-right text-transparent">
								{said.me}
							</p>
						) : null}
						{!said.agent && !said.me ? (
							<p className="text-white/60">
								{status}
								<span className="block text-white">{name} is on the line</span>
							</p>
						) : null}
					</div>
					{note ? (
						<p
							role="alert"
							className="relative mt-3 text-[13px] leading-snug text-white"
						>
							{note}
						</p>
					) : null}
					<MicWave
						on={!hold.muted && !hold.paused}
						speaking={phase === 'speaking' && !hold.paused}
						level={rtLive ? rtLevel : undefined}
					/>
					{/* pause and hang up as small glass buttons; the microphone as the orange orb bottom-right */}
					<footer className="relative mt-6 flex items-end justify-between">
						<div className="flex gap-2">
							<button
								type="button"
								onClick={togglePause}
								aria-pressed={hold.paused}
								aria-label={hold.paused ? 'Resume' : 'Pause'}
								title={hold.paused ? 'Resume' : 'Pause'}
								className={`${glass} ${hold.paused ? 'bg-white/45' : ''}`}
							>
								{hold.paused ? <PlayIcon /> : <PauseIcon />}
							</button>
							<button
								type="button"
								onClick={end}
								aria-label="End the call"
								title="End the call"
								className={glass}
							>
								<span className="rotate-[135deg]">
									<PhoneIcon />
								</span>
							</button>
						</div>
						<button
							type="button"
							onClick={toggleMute}
							aria-pressed={hold.muted}
							aria-label={hold.muted ? 'Unmute' : 'Mute'}
							title={hold.muted ? 'Unmute' : 'Mute'}
							className={`flex h-[78px] w-[78px] items-center justify-center rounded-full border border-white/40 text-white transition-transform duration-300 ease-[var(--ios-spring)] hover:scale-105 focus-visible:outline-2 focus-visible:outline-white ${
								hold.muted
									? 'bg-white/25 backdrop-blur-md'
									: 'bg-[radial-gradient(circle_at_32%_28%,#ffd0a0_0%,#ff8a3d_38%,#f2581f_72%,#d9420f_100%)] shadow-[inset_0_3px_8px_rgba(255,255,255,0.6),inset_0_-6px_12px_rgba(150,30,0,0.35),0_0_0_8px_rgba(255,140,70,0.18),0_16px_34px_-10px_rgba(240,80,30,0.85)]'
							}`}
						>
							{hold.muted ? <MicOffIcon /> : <MicIcon />}
						</button>
					</footer>
				</section>
			)}
		</>
	);
};
