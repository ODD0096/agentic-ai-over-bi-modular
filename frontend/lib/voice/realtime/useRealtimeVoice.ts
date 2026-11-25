'use client';

// The realtime voice engine for the voice screens (Realtime Voice Engine spec RV-05): whether the platform has it on
// (`GET /api/voice/config`), and one session's live state as the screens show it — the person's partial and final
// words, the agent's words as they are spoken, the phase, and the controls. The answer itself comes from the Chief of
// Staff through the bridge and is saved in the conversation by the chat (onAnswered lets the chat reload it).
import { useCallback, useEffect, useRef, useState } from 'react';
import { createVoiceSession } from './session';
import type { EffectiveVoiceConfig, VoiceEvent, VoiceSessionController, VoiceState } from './types';
import { voiceBrowserService } from '@core/services/browser/voice';

let cached: Promise<EffectiveVoiceConfig | null> | null = null;

/** The caller's voice settings, read once per page; null when the API has no voice engine. */
export function useVoiceConfig(): EffectiveVoiceConfig | null | undefined {
	const [cfg, setCfg] = useState<EffectiveVoiceConfig | null | undefined>(undefined);
	useEffect(() => {
		cached ??= voiceBrowserService
			.getConfig()
			.then((r) => (r.ok ? (r.json() as Promise<EffectiveVoiceConfig>) : null))
			.catch(() => null);
		let live = true;
		void cached.then((c) => live && setCfg(c));
		return () => {
			live = false;
		};
	}, []);
	return cfg;
}

export type RealtimeTurn = {
	id: string;
	role: 'user' | 'agent';
	text: string;
	interrupted?: boolean;
	final?: boolean;
};

export function useRealtimeVoice(opts: {
	conversationId: () => Promise<string | undefined>;
	onAnswered?: () => void;
	/** the agent's name for the spoken greeting */
	agentName?: string;
}) {
	const [state, setState] = useState<VoiceState>('idle');
	const [turns, setTurns] = useState<RealtimeTurn[]>([]);
	const [partial, setPartial] = useState('');
	const [error, setError] = useState<string | null>(null);
	const [muted, setMuted] = useState(false);
	// words of each answer heard so far (captions follow the voice, not the text's arrival)
	const [spoken, setSpoken] = useState<Record<string, number>>({});
	const session = useRef<VoiceSessionController | null>(null);
	const optsRef = useRef(opts);
	useEffect(() => {
		optsRef.current = opts;
	});

	const onEvent = useCallback((e: VoiceEvent) => {
		switch (e.type) {
			case 'session.state':
				setState(e.state);
				break;
			case 'user.transcript.partial':
				setPartial((p) => (e.replace ? e.text : p + e.text));
				break;
			case 'user.transcript.final':
				setPartial('');
				if (e.text)
					setTurns((t) => [
						...t,
						{ id: `u-${e.itemId}`, role: 'user', text: e.text, final: true },
					]);
				break;
			case 'assistant.transcript.delta':
				setTurns((t) => {
					const id = `a-${e.responseId}`;
					const i = t.findIndex((x) => x.id === id);
					if (i < 0) return [...t, { id, role: 'agent', text: e.text }];
					const next = [...t];
					next[i] = { ...next[i]!, text: next[i]!.text + e.text };
					return next;
				});
				break;
			case 'assistant.transcript.final':
				setTurns((t) => {
					const id = `a-${e.responseId}`;
					const rest = t.filter((x) => x.id !== id);
					return e.text
						? [
								...rest,
								{
									id,
									role: 'agent',
									text: e.text,
									interrupted: e.interrupted,
									final: true,
								},
							]
						: rest;
				});
				if (!e.interrupted) optsRef.current.onAnswered?.();
				break;
			case 'error':
				setError(e.code);
				break;
		}
	}, []);

	useEffect(() => {
		const s = createVoiceSession();
		session.current = s;
		const off = s.onEvent(onEvent);
		let cancelled = false;
		void (async () => {
			const conv = await optsRef.current.conversationId().catch(() => undefined);
			if (cancelled) return;
			await s.connect(conv, { agentName: optsRef.current.agentName }).catch(() => undefined);
		})();
		return () => {
			cancelled = true;
			off();
			void s.close();
			session.current = null;
		};
	}, [onEvent]);

	// while an answer plays, read how far the audio is, every frame
	useEffect(() => {
		let raf = 0;
		const tick = () => {
			const s = session.current;
			if (s) {
				const next: Record<string, number> = {};
				for (const t of turns)
					if (t.role === 'agent') next[t.id] = s.spokenWords(t.id.slice(2));
				setSpoken((prev) => {
					for (const k of Object.keys(next)) if (prev[k] !== next[k]) return next;
					return prev;
				});
			}
			raf = requestAnimationFrame(tick);
		};
		raf = requestAnimationFrame(tick);
		return () => cancelAnimationFrame(raf);
	}, [turns]);

	return {
		state,
		turns,
		spoken,
		outputLevel: () => session.current?.outputLevel() ?? 0,
		partial,
		error,
		muted,
		mute: (m: boolean) => {
			setMuted(m);
			session.current?.mute(m);
		},
		interrupt: () => session.current?.interrupt(),
	};
}
