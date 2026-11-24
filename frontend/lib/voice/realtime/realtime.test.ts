// RV-01: the normalizer's transcript and interruption rules, and the session controller against a mock provider
// (spec §12 RV-01 "one test controller that handles interleaved audio, partial/final, interrupt, reconnect").
import { describe, expect, it, vi } from 'vitest';
import { createNormalizer } from './events';
import { createVoiceSession, type SessionDeps, type Socket } from './session';
import type { VoiceEvent } from './types';

const ev = (type: string, extra: Record<string, unknown> = {}) => ({ type, ...extra });

describe('normalizer', () => {
	it('partials grow or are rewritten, the final replaces them once and nothing follows it', () => {
		const n = createNormalizer();
		const out: VoiceEvent[] = [];
		const feed = (e: Record<string, unknown>) => out.push(...n.push(e as never).events);
		feed(ev('session.created'));
		feed(ev('input_audio_buffer.speech_started'));
		feed(
			ev('conversation.item.input_audio_transcription.delta', {
				item_id: 'i1',
				delta: 'What is',
			}),
		);
		feed(
			ev('speech_to_speech.input_audio_transcription.snapshot', {
				item_id: 'i1',
				text: 'What is EBITDA',
			}),
		);
		feed(
			ev('conversation.item.input_audio_transcription.completed', {
				item_id: 'i1',
				transcript: 'What is EBITDA? ',
			}),
		);
		feed(
			ev('conversation.item.input_audio_transcription.delta', {
				item_id: 'i1',
				delta: 'late',
			}),
		);
		feed(
			ev('conversation.item.input_audio_transcription.completed', {
				item_id: 'i1',
				transcript: 'again',
			}),
		);
		const user = out.filter((e) => e.type.startsWith('user.'));
		expect(user).toEqual([
			{ type: 'user.transcript.partial', itemId: 'i1', text: 'What is', replace: false },
			{
				type: 'user.transcript.partial',
				itemId: 'i1',
				text: 'What is EBITDA',
				replace: true,
			},
			{ type: 'user.transcript.final', itemId: 'i1', text: 'What is EBITDA?' },
		]);
		expect(
			out
				.filter((e) => e.type === 'session.state')
				.map((e) => (e as { state: string }).state),
		).toEqual(['listening', 'user_speaking', 'thinking']);
	});

	it('barge-in ends the answer with only what was said, and drops its late audio', () => {
		const n = createNormalizer();
		n.push(ev('session.created') as never);
		n.push(ev('response.created', { response: { id: 'r1' } }) as never);
		n.push(
			ev('response.output_audio_transcript.delta', {
				response_id: 'r1',
				delta: 'EBITDA was ',
			}) as never,
		);
		expect(
			n.push(ev('response.output_audio.delta', { response_id: 'r1', delta: 'AAAA' }) as never)
				.audio,
		).toBeTruthy();
		const cut = n.push(ev('input_audio_buffer.speech_started') as never).events;
		expect(cut).toContainEqual({
			type: 'assistant.transcript.final',
			responseId: 'r1',
			text: 'EBITDA was',
			interrupted: true,
		});
		expect(
			n.push(ev('response.output_audio.delta', { response_id: 'r1', delta: 'BBBB' }) as never)
				.audio,
		).toBeUndefined();
		expect(
			n.push(
				ev('response.output_audio_transcript.delta', {
					response_id: 'r1',
					delta: '15,008',
				}) as never,
			).events,
		).toEqual([]);
	});
});

function mockProvider() {
	let sock: (Socket & { sent: string[] }) | null = null;
	const mic = {
		start: vi.fn(async (f: (b: ArrayBuffer) => void) => f(new Int16Array(320).buffer)),
		setMuted: vi.fn(),
		level: () => 0,
		stop: vi.fn(),
	};
	const player = {
		play: vi.fn(),
		flush: vi.fn(),
		setPaused: vi.fn(),
		speaking: () => false,
		now: () => 0,
		scheduledEnd: () => 0,
		level: () => 0,
		close: vi.fn(),
	};
	const deps: SessionDeps = {
		requestGrant: vi.fn(async () => ({
			session_id: 's1',
			grant: 'G',
			ws_url: 'ws://gw/api/voice/realtime',
			expires_in: 60,
			max_session_seconds: 1800,
			conversation_id: 'c1',
		})),
		endSession: vi.fn(async () => undefined),
		openSocket: (url: string) => {
			const sent: string[] = [];
			sock = {
				sent,
				url,
				send(d: string) {
					sent.push(d);
				},
				close: vi.fn(),
				onmessage: null,
				onclose: null,
				onopen: null,
			} as never;
			queueMicrotask(() => sock!.onopen?.());
			return sock!;
		},
		mic: () => mic,
		player: () => player,
	};
	const server = (e: Record<string, unknown>) => sock!.onmessage?.({ data: JSON.stringify(e) });
	return { deps, mic, player, server, socket: () => sock! };
}

describe('session controller (mock provider)', () => {
	it('connects with the grant, streams audio, plays the answer, flushes on interrupt and cleans up', async () => {
		const p = mockProvider();
		const s = createVoiceSession(p.deps);
		const seen: VoiceEvent[] = [];
		s.onEvent((e) => seen.push(e));
		await s.connect('c1');
		expect(p.deps.requestGrant).toHaveBeenCalledWith('c1', undefined, undefined);
		expect((p.socket() as unknown as { url: string }).url).toBe(
			'ws://gw/api/voice/realtime?grant=G',
		);
		const sent = p.socket().sent.map((x) => JSON.parse(x).type);
		expect(sent).toEqual(['session.update', 'input_audio_buffer.append']);
		expect(JSON.stringify(p.socket().sent[0])).not.toContain('instructions');
		p.server(ev('response.created', { response: { id: 'r1' } }));
		p.server(
			ev('response.output_audio_transcript.delta', { response_id: 'r1', delta: 'Hello' }),
		);
		p.server(ev('response.output_audio.delta', { response_id: 'r1', delta: 'AAAA' }));
		expect(p.player.play).toHaveBeenCalledTimes(1);
		s.interrupt();
		expect(p.player.flush).toHaveBeenCalled();
		expect(JSON.parse(p.socket().sent.at(-1)!).type).toBe('response.cancel');
		p.server(ev('response.output_audio.delta', { response_id: 'r1', delta: 'BBBB' }));
		expect(p.player.play).toHaveBeenCalledTimes(1);
		await s.close();
		expect(p.mic.stop).toHaveBeenCalled();
		expect(p.deps.endSession).toHaveBeenCalledWith('s1');
		expect(seen.at(-1)).toEqual({ type: 'session.state', state: 'closed' });
	});

	it('says why when the engine is down, and never falls back to browser speech', async () => {
		const p = mockProvider();
		const s = createVoiceSession(p.deps);
		const seen: VoiceEvent[] = [];
		s.onEvent((e) => seen.push(e));
		await s.connect();
		p.socket().onclose?.({ code: 4503, reason: 'engine' });
		expect(seen).toContainEqual({
			type: 'error',
			code: 'engine_unavailable',
			recoverable: true,
		});
		expect(p.mic.stop).toHaveBeenCalled();
	});

	it('a full engine answers busy (429) as a recoverable error', async () => {
		const p = mockProvider();
		p.deps.requestGrant = vi.fn(async () => {
			throw Object.assign(new Error('busy'), { status: 429 });
		});
		const s = createVoiceSession(p.deps);
		const seen: VoiceEvent[] = [];
		s.onEvent((e) => seen.push(e));
		await expect(s.connect()).rejects.toThrow();
		expect(seen).toContainEqual({ type: 'error', code: 'busy', recoverable: true });
	});
});
