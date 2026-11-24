// The speech server's Realtime events as domain events (Realtime Voice Engine spec §6). Pure: one engine event in,
// zero or more VoiceEvents and an optional audio chunk out, so it is unit-tested without a browser.
//
// Rules from the spec:
// - a transcription delta appends to its item (replace=false), a snapshot rewrites it (replace=true), `completed` is
//   authoritative and ends the item; nothing arrives for an item after its final;
// - the assistant's words stream as deltas; the final is the spoken transcript, marked interrupted when the response
//   was cancelled — only what was actually said, never the unheard rest;
// - after an interruption every late audio or transcript chunk of the old response is dropped (no stale audio).
import type { EngineEvent, VoiceEvent, VoiceState } from './types';

export type Normalized = { events: VoiceEvent[]; audio?: { responseId: string; base64: string } };

export function createNormalizer() {
	const finalItems = new Set<string>();
	const deadResponses = new Set<string>();
	const spoken = new Map<string, string>();
	let current: string | null = null;
	let state: VoiceState = 'connecting';

	const set = (s: VoiceState, out: VoiceEvent[]) => {
		if (s !== state) {
			state = s;
			out.push({ type: 'session.state', state: s });
		}
	};

	/** The person barged in or pressed Stop: the running response is dead from now on. */
	const interrupt = (): VoiceEvent[] => {
		const out: VoiceEvent[] = [];
		if (current) {
			deadResponses.add(current);
			out.push({
				type: 'assistant.transcript.final',
				responseId: current,
				text: (spoken.get(current) ?? '').trim(),
				interrupted: true,
			});
			spoken.delete(current);
			current = null;
		}
		return out;
	};

	const push = (ev: EngineEvent): Normalized => {
		const out: VoiceEvent[] = [];
		const rid = ev.response_id ?? ev.response?.id ?? '';
		if (rid && deadResponses.has(rid)) return { events: out };
		switch (ev.type) {
			case 'session.created':
			case 'session.updated':
				if (state === 'connecting') set('listening', out);
				break;
			case 'input_audio_buffer.speech_started':
				if (current && state === 'speaking') out.push(...interrupt());
				set('user_speaking', out);
				break;
			case 'input_audio_buffer.speech_stopped':
				set('thinking', out);
				break;
			case 'conversation.item.input_audio_transcription.delta':
				if (ev.item_id && !finalItems.has(ev.item_id) && ev.delta)
					out.push({
						type: 'user.transcript.partial',
						itemId: ev.item_id,
						text: ev.delta,
						replace: false,
					});
				break;
			case 'speech_to_speech.input_audio_transcription.snapshot': {
				const text = (ev.text ?? ev.transcript ?? '') as string;
				if (ev.item_id && !finalItems.has(ev.item_id))
					out.push({
						type: 'user.transcript.partial',
						itemId: ev.item_id,
						text,
						replace: true,
					});
				break;
			}
			case 'conversation.item.input_audio_transcription.completed':
				if (ev.item_id && !finalItems.has(ev.item_id)) {
					finalItems.add(ev.item_id);
					out.push({
						type: 'user.transcript.final',
						itemId: ev.item_id,
						text: (ev.transcript ?? '').trim(),
					});
				}
				set('thinking', out);
				break;
			case 'response.created':
				current = rid || current;
				break;
			case 'response.output_audio_transcript.delta':
				if (rid && ev.delta) {
					current = rid;
					spoken.set(rid, (spoken.get(rid) ?? '') + ev.delta);
					out.push({
						type: 'assistant.transcript.delta',
						responseId: rid,
						text: ev.delta,
					});
				}
				break;
			case 'response.output_audio.delta':
				if (rid && ev.delta) {
					current = rid;
					set('speaking', out);
					return { events: out, audio: { responseId: rid, base64: ev.delta } };
				}
				break;
			case 'response.output_audio_transcript.done':
				if (rid) {
					out.push({
						type: 'assistant.transcript.final',
						responseId: rid,
						text: (ev.transcript ?? spoken.get(rid) ?? '').trim(),
						interrupted: false,
					});
					spoken.delete(rid);
				}
				break;
			case 'response.done': {
				const status = ev.response?.status;
				if (rid && (status === 'cancelled' || status === 'incomplete') && spoken.has(rid)) {
					current = rid;
					out.push(...interrupt());
				}
				if (rid === current) current = null;
				if (state !== 'user_speaking') set('listening', out);
				break;
			}
			case 'error':
				out.push({
					type: 'error',
					code: ev.error?.type ?? 'engine_error',
					recoverable: true,
				});
				break;
		}
		return { events: out };
	};

	return { push, interrupt, state: () => state };
}
