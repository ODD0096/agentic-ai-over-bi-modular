'use client';

/* Dictation in the chat box (as ChatGPT's microphone): speak, and the words land in the box to send.
   Uses the same speech engines as voice mode; hidden when this browser cannot recognise speech. */

import { useEffect, useMemo, useState } from 'react';
import { createVoiceEngines } from '@/lib/voice/engines';
import { uiLang } from '@/lib/i18n/lang';
import { MicIcon } from './icons';
import { plainError } from '@/lib/failText';

export function Dictation({ onText }: { onText: (text: string) => void }) {
	const input = useMemo(
		() => (typeof window === 'undefined' ? null : createVoiceEngines().input),
		[],
	);
	const [on, setOn] = useState(false);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => () => input?.stop(), [input]);
	if (!input?.supported) return null;

	const toggle = () => {
		if (on) {
			input.stop();
			setOn(false);
			return;
		}
		setError(null);
		input.start(uiLang() === 'ar' ? 'ar' : 'en', {
			onListening: setOn,
			onFinal: (t) => {
				if (t.trim()) onText(t.trim());
				setOn(false);
			},
			onError: (e) => {
				setError(plainError(e));
				setOn(false);
			},
		});
	};
	return (
		<button
			type="button"
			className={`ff-dictate ${on ? 'ff-dictate-on' : ''}`}
			onClick={toggle}
			aria-pressed={on}
			aria-label={on ? 'Stop dictation' : 'Dictate'}
			title={error ?? (on ? 'Listening… click to stop' : 'Dictate')}
		>
			<MicIcon />
		</button>
	);
}
