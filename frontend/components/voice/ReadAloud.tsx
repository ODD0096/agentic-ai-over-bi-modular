'use client';

/* "Read aloud" in a message's action row: the agent's voice reads the answer (charts and code are
   skipped, figures are said in words and in the reader's currency; in Arabic it reads an Arabic
   translation); a second click stops it. One voice for the page: starting one stops any other. */

import { useEffect, useRef, useState } from 'react';
import { uiLang } from '@/lib/i18n/lang';
import { convertDollars } from '@/lib/money';
import { usePersonal } from '@/lib/personal/usePersonal';
import { spokenText } from '@/lib/voice/arabic';
import { answerOnly } from '@/lib/voice/speakable';
import { voiceProfile } from '@/lib/voice/dialect';
import { speechOutput } from '@/lib/voice/engines';
import { SpeakerIcon, StopIcon } from './icons';
import styles from './voice.module.css';

let reader: (() => void) | null = null; // resets the button that is reading now

export function ReadAloud({ text }: { text: string }) {
	const personal = usePersonal();
	const [reading, setReading] = useState(false);
	const reset = useRef(() => setReading(false));
	const out = speechOutput();

	useEffect(() => {
		const mine = reset.current;
		return () => {
			if (reader === mine) {
				out.cancel();
				reader = null;
			}
		};
	}, [out]);

	if (!out.supported) return null;

	const toggle = async () => {
		if (reading) {
			out.cancel();
			setReading(false);
			reader = null;
			return;
		}
		reader?.();
		reader = reset.current;
		const lang = uiLang();
		setReading(true);
		const voice = voiceProfile(personal?.agent?.look, personal?.settings);
		const said = answerOnly(text);
		const words = await spokenText(
			personal?.money ? convertDollars(said, personal.money) : said,
			lang,
			{ dialect: voice.dialect, gender: voice.gender },
		);
		if (!words) return setReading(false);
		if (reader !== reset.current) return; // another button started meanwhile
		out.speak(words, lang, {
			voice: { locale: voice.locale, gender: voice.gender },
			onEnd: () => {
				setReading(false);
				if (reader === reset.current) reader = null;
			},
			onError: () => setReading(false),
		});
	};

	return (
		<button
			type="button"
			className={styles.readAloud}
			onClick={() => void toggle()}
			aria-pressed={reading}
			aria-label={reading ? 'Stop reading' : 'Read aloud'}
			title={reading ? 'Stop reading' : 'Read aloud'}
		>
			{reading ? <StopIcon /> : <SpeakerIcon />}
		</button>
	);
}
