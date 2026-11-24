// One realtime voice session (Realtime Voice Engine spec §8, RV-01): a grant from our API, one WebSocket to the
// gateway (never to the speech server), the shared microphone, the player, and the normalizer. Everything outside
// the browser is injectable, so the same controller runs against a mock provider in unit tests.
//
// No hidden fallback (spec RV-FR-015): when the engine or the network fails, the session says so with an `error`
// and the `error` state; it never switches to the browser's own speech.
import {
	browserMic,
	browserPlayer,
	fromBase64,
	toBase64,
	type MicCapture,
	type SpeechPlayer,
} from './audio';
import { createNormalizer } from './events';
import type { EngineEvent, VoiceEvent, VoiceSessionController, VoiceSessionGrant } from './types';

export interface Socket {
	send(data: string): void;
	close(): void;
	onmessage: ((e: { data: string }) => void) | null;
	onclose: ((e: { code: number; reason: string }) => void) | null;
	onopen: (() => void) | null;
}

const GREETED = [
	'khalid',
	'rashid',
	'faisal',
	'youssef',
	'omar',
	'noura',
	'mariam',
	'aisha',
	'nour',
	'salma',
];

export type SessionDeps = {
	/** the greeting's recording (public/voice/greetings/<voice>/<name>.wav); null when there is none */
	greeting?: (
		voice: string,
		name: string | undefined,
	) => Promise<{ audio: ArrayBuffer; text: string } | null>;
	requestGrant: (
		conversationId?: string,
		evidence?: string,
		agentName?: string,
	) => Promise<VoiceSessionGrant>;
	endSession: (sessionId: string) => Promise<void>;
	openSocket: (url: string) => Socket;
	mic: () => MicCapture;
	player: () => SpeechPlayer;
};

async function json<T>(res: Response): Promise<T> {
	if (!res.ok) {
		const d = (await res.json().catch(() => ({}))) as { detail?: string };
		throw Object.assign(new Error(d.detail ?? `voice ${res.status}`), { status: res.status });
	}
	return res.json() as Promise<T>;
}

export const browserDeps: SessionDeps = {
	requestGrant: async (conversationId, evidence, agentName) =>
		json<VoiceSessionGrant>(
			await fetch('/api/voice/session', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					conversation_id: conversationId ?? null,
					evidence: evidence ?? null,
					agent_name: agentName ?? null,
				}),
			}),
		),
	endSession: async (id) => {
		await fetch(`/api/voice/session/${encodeURIComponent(id)}/end`, { method: 'POST' }).catch(
			() => undefined,
		);
	},
	openSocket: (url) => new WebSocket(url) as unknown as Socket,
	greeting: async (voice, name) => {
		const slug = name && GREETED.includes(name.toLowerCase()) ? name.toLowerCase() : 'default';
		const res = await fetch(`/voice/greetings/${encodeURIComponent(voice)}/${slug}.wav`).catch(
			() => null,
		);
		if (!res?.ok) return null;
		const text =
			slug === 'default'
				? 'Hi. What would you like to know?'
				: `Hi, I'm ${name}. What would you like to know?`;
		return { audio: await res.arrayBuffer(), text };
	},
	mic: () => browserMic(),
	player: () => browserPlayer(),
};

export function createVoiceSession(deps: SessionDeps = browserDeps): VoiceSessionController {
	const handlers = new Set<(e: VoiceEvent) => void>();
	const emit = (e: VoiceEvent) => handlers.forEach((h) => h(e));
	let norm = createNormalizer();
	let socket: Socket | null = null;
	let mic: MicCapture | null = null;
	let player: SpeechPlayer | null = null;
	let grant: VoiceSessionGrant | null = null;
	let closed = false;
	// each spoken stretch of an answer: its words and when its audio plays on the player's clock
	type Segment = { rid: string; words: number; start: number; end: number };
	let segments: Segment[] = [];
	let greetingUntil = 0; // the player's clock until which the greeting plays

	const send = (ev: Record<string, unknown>) => socket?.send(JSON.stringify(ev));

	const teardown = () => {
		mic?.stop();
		player?.close();
		socket?.close();
		mic = player = socket = null;
	};

	return {
		async connect(conversationId, opts) {
			closed = false;
			segments = [];
			norm = createNormalizer();
			emit({ type: 'session.state', state: 'connecting' });
			try {
				grant = await deps.requestGrant(conversationId, opts?.evidence, opts?.agentName);
			} catch (e) {
				const status = (e as { status?: number }).status;
				emit({
					type: 'error',
					code: status === 429 ? 'busy' : status === 503 ? 'disabled' : 'grant_failed',
					recoverable: status === 429,
				});
				emit({ type: 'session.state', state: 'error' });
				throw e;
			}
			player = deps.player();
			socket = deps.openSocket(`${grant.ws_url}?grant=${encodeURIComponent(grant.grant)}`);
			socket.onmessage = (m) => {
				let ev: EngineEvent;
				try {
					ev = JSON.parse(m.data) as EngineEvent;
				} catch {
					return;
				}
				// the person speaks over the greeting: it stops at once (it is the page's, not the engine's)
				if (
					ev.type === 'input_audio_buffer.speech_started' &&
					player &&
					player.now() < greetingUntil
				) {
					player.flush();
					greetingUntil = 0;
					emit({
						type: 'assistant.transcript.final',
						responseId: 'greeting',
						text: '',
						interrupted: true,
					});
				}
				const out = norm.push(ev);
				for (const x of out.events) {
					if (x.type === 'assistant.transcript.delta' && player) {
						const t = player.scheduledEnd();
						segments.push({
							rid: x.responseId,
							words: x.text.split(/\s+/).filter(Boolean).length,
							start: t,
							end: t,
						});
					}
				}
				if (
					out.events.some((x) => x.type === 'assistant.transcript.final' && x.interrupted)
				)
					player?.flush();
				if (out.audio && player) {
					player.play(fromBase64(out.audio.base64));
					const seg = [...segments]
						.reverse()
						.find((g) => g.rid === out.audio!.responseId);
					if (seg) seg.end = player.scheduledEnd();
				}
				out.events.forEach(emit);
			};
			socket.onclose = (e) => {
				if (closed) return;
				teardown();
				emit({
					type: 'error',
					code:
						e.code === 4503
							? 'engine_unavailable'
							: e.code === 4401
								? 'grant_rejected'
								: 'disconnected',
					recoverable: true,
				});
				emit({ type: 'session.state', state: 'error' });
			};
			await new Promise<void>((resolve) => {
				if (!socket) return resolve();
				socket.onopen = () => resolve();
			});
			send({
				type: 'session.update',
				session: {
					type: 'realtime',
					extensions: ['speech_to_speech.input_audio_transcription.snapshot'],
					audio: {
						input: { turn_detection: { type: 'server_vad', interrupt_response: true } },
						output: {},
					},
				},
			});
			// the call opens with the agent's greeting, played here (owner, 22 Nov 2026); captions follow it
			const voice =
				(grant.config?.voice_id ?? 'kokoro:bf_isabella').split(':').pop() ?? 'bf_isabella';
			const g = await deps.greeting?.(voice, opts?.agentName).catch(() => null);
			if (g && player?.playFile && !closed) {
				const start = player.scheduledEnd();
				await player.playFile(g.audio).catch(() => undefined);
				greetingUntil = player.scheduledEnd();
				segments.push({
					rid: 'greeting',
					words: g.text.split(/\s+/).length,
					start,
					end: greetingUntil,
				});
				emit({ type: 'assistant.transcript.delta', responseId: 'greeting', text: g.text });
				emit({
					type: 'assistant.transcript.final',
					responseId: 'greeting',
					text: g.text,
					interrupted: false,
				});
			}
			mic = deps.mic();
			try {
				await mic.start((pcm) =>
					send({ type: 'input_audio_buffer.append', audio: toBase64(pcm) }),
				);
			} catch {
				emit({ type: 'error', code: 'mic_denied', recoverable: false });
				await this.close();
				throw new Error('mic_denied');
			}
		},
		level: () => mic?.level() ?? 0,
		spokenWords(responseId) {
			const mine = segments.filter((g) => g.rid === responseId);
			const now = player?.now() ?? 0;
			// no timed audio for it, or all of it has played: the whole answer shows
			if (!mine.length || now >= mine[mine.length - 1]!.end) return Number.MAX_SAFE_INTEGER;
			let n = 0;
			for (const g of mine) {
				if (now >= g.end) n += g.words;
				else if (now > g.start && g.end > g.start)
					n += Math.floor((g.words * (now - g.start)) / (g.end - g.start));
			}
			return n;
		},
		outputLevel: () => player?.level() ?? 0,
		mute(muted) {
			mic?.setMuted(muted);
			emit({ type: 'session.state', state: muted ? 'muted' : 'listening' });
		},
		pause(paused) {
			player?.setPaused(paused);
			mic?.setMuted(paused);
			emit({ type: 'session.state', state: paused ? 'paused' : 'listening' });
		},
		interrupt() {
			player?.flush();
			send({ type: 'response.cancel' });
			norm.interrupt().forEach(emit);
		},
		async selectOutputDevice(deviceId) {
			await player?.selectOutputDevice?.(deviceId);
		},
		async close() {
			closed = true;
			const id = grant?.session_id;
			teardown();
			if (id) await deps.endSession(id);
			emit({ type: 'session.state', state: 'closed' });
		},
		onEvent(handler) {
			handlers.add(handler);
			return () => handlers.delete(handler);
		},
	};
}
