'use client';

import { useEffect, useState } from 'react';
import { uiLang } from '@/lib/i18n/lang';
import S from './suggest.module.css';
import { AgentPicker } from './AgentPicker';
import { AgentGrid, BAND_NOTE } from './AgentGrid';
import { AGENT_FIGURES } from '@/components/personal/agents';
import { usePersonal } from '@/lib/personal/usePersonal';
import { useTenant } from '@/lib/tenant/context';

type Starters = { questions: string[]; kind?: string };

/**
 * The empty chat: starter questions in the middle (generated from the data), the input below; they fade out once
 * the first question is asked. The proactive insight cards on top were removed (owner, 20 Nov 2026).
 */
export const ChatHome = ({
	onPick,
	leaving,
}: {
	onPick: (q: string) => void;
	leaving: boolean;
}) => {
	const [starters, setStarters] = useState<string[] | null>(null);
	// "chief_of_staff" when the starter questions show the Chief of Staff and its team (the line under the title says so)
	const [starterKind, setStarterKind] = useState<string>('');
	const chatDot = usePersonal()?.agent;
	const tenant = useTenant();

	useEffect(() => {
		let live = true;
		fetch('/api/chat-suggestions', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ history: [], count: 4, lang: uiLang() }),
		})
			.then((r) => (r.ok ? r.json() : { questions: [] }))
			.then((d: Starters) => {
				if (!live) return;
				setStarters(d.questions);
				setStarterKind(d.kind ?? '');
			})
			.catch(() => live && setStarters([]));
		return () => {
			live = false;
		};
	}, []);

	return (
		<div className={`ff-home ${leaving ? 'ff-home-leaving' : ''}`} aria-hidden={leaving}>
			<section
				className={`ff-home-center ${starterKind === 'chief_of_staff' ? 'ff-home-center-cos' : ''}`}
			>
				{starterKind === 'chief_of_staff' && (
					<div className="ff-cos-label">
						<span>Chief of Staff agent</span>
						<b data-no-translate>
							{AGENT_FIGURES.find(
								(f) =>
									f.id ===
									(chatDot?.look?.kind === 'figure' ? chatDot.look.id : 'salma'),
							)?.name ?? 'Salma'}
						</b>
					</div>
				)}
				{/* nothing until the starters say whether the Chief of Staff is on: no flash of the old title and
				    placeholder chips (owner, 22 Nov 2026) */}
				{starters !== null && <AgentPicker big={starterKind === 'chief_of_staff'} />}
				{/* with the Chief of Staff on, its agents below take the place of the title and the starter questions
				    (owner, 20 Nov 2026) */}
				{starters !== null && starterKind !== 'chief_of_staff' && (
					<>
						<h1>{tenant?.home_title ?? 'Ask your data'}</h1>
						<p>
							{chatDot ? <b data-no-translate>{chatDot.name}</b> : 'The analyst'}
							{starterKind === 'chief_of_staff'
								? ' and its team of finance agents analyse the data, run scenarios and forecasts, and draft dashboards and tasks for you to keep.'
								: ' searches the data, writes the SQL and answers with figures and charts.'}
						</p>
						<div className="ff-home-prompts">
							{starters === null
								? [0, 1, 2, 3].map((i) => (
										<span
											key={i}
											className="ff-chip-skel h-10 rounded-full"
											style={{ width: 220 }}
										/>
									))
								: starters.map((q) => (
										<button
											key={q}
											type="button"
											className={`ff-chip ${S.glass}`}
											onClick={() => onPick(q)}
										>
											{q}
										</button>
									))}
						</div>
						{starters?.some((q) => /80% band/i.test(q)) && (
							<p className="mt-1 text-xs text-[var(--ff-fg-muted)]">{BAND_NOTE}</p>
						)}
					</>
				)}
			</section>

			{/* the top agents of the Chief of Staff's team (owner, 20 Nov 2026) */}
			{starterKind === 'chief_of_staff' && <AgentGrid onPick={onPick} />}
		</div>
	);
};
