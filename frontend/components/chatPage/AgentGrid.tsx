// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useEffect, useState } from 'react';
import { AgentAvatar } from '@components/personal/agents';
import { StepIcon } from './SidekickSteps';
import S from './agentGrid.module.css';
import { chatBrowserService } from '@core/services/browser/chatBrowser';


/* The empty chat's top agents (owner, 20 Nov 2026): forecasting, scenario planning, budgeting and variance. Each card
   says what the agent does, whether it is switched on (Admin → Agents → Chief of Staff team) and three questions for
   the organisation's own data; a question goes to the Chief of Staff, who calls the agent when its method adds
   something. Shown only when the Chief of Staff is on; nothing is shown while the API has no cards. */

export const BAND_NOTE =
	'80% band: the range the forecast expects the actual to fall in 8 times out of 10; outside it, the forecast missed.';

type Card = {
	id: string;
	name: string;
	subtitle: string;
	figure: string;
	on: boolean;
	questions: string[];
	/** the question that is team work (the Chief of Staff calls more than one agent for it) */
	team_question?: number;
};

export const AgentGrid = ({ onPick }: { onPick: (q: string) => void }) => {
	const [cards, setCards] = useState<Card[] | null>(null);
	useEffect(() => {
		let live = true;
		let timer: ReturnType<typeof setTimeout> | undefined;
		// a card without questions (the model was not reachable when they were written) asks again a few times
		// rather than standing empty (owner, 22 Nov 2026)
		const load = (left: number) =>
			chatBrowserService.listAgents()
				.then((r) => (r.ok ? r.json() : { agents: [] }))
				.then((b: { agents?: Card[] }) => {
					if (!live) return;
					const got = b.agents ?? [];
					setCards(got);
					if (left > 0 && got.some((c) => !c.questions.length)) timer = setTimeout(() => load(left - 1), 8000);
				})
				.catch(() => live && setCards([]));
		load(4);
		return () => {
			live = false;
			if (timer) clearTimeout(timer);
		};
	}, []);
	if (cards !== null && cards.length === 0) return null;
	return (
		<section aria-label="Agents" className={S.panel}>
			<h2 className={S.heading}>Agentic Team Mates</h2>
			<div className={S.grid}>
				{(cards ?? [null, null, null]).map((c, i) => (
					<article key={c?.id ?? i} className={S.card} aria-label={c?.name}>
						{c === null ? (
							<>
								<span className={S.skel} />
								<span className={S.skel} />
								<span className={S.skel} />
							</>
						) : (
							<>
								<div className="flex items-start gap-3">
									<span className={S.badge}>
										<AgentAvatar
											look={{ kind: 'figure', id: c.figure }}
											size={34}
										/>
									</span>
									<div className="min-w-0 flex-1">
										<p className={S.name}>{c.name}</p>
										<p className={S.sub}>{c.subtitle}</p>
									</div>
									<span
										className={`${S.dot} ${c.on ? S.on : ''} mt-1.5`}
										title={
											c.on ? 'Switched on' : 'Switched off in Admin → Agents'
										}
										aria-label={c.on ? 'Switched on' : 'Switched off'}
									/>
								</div>
								{!c.questions.length && (
									<>
										<span className={S.skel} />
										<span className={S.skel} />
										<span className={S.skel} />
									</>
								)}
								{c.questions.map((q, qi) => (
									<button
										key={q}
										type="button"
										className={`${S.ask} ${qi === c.team_question ? S.askTeam : ''}`}
										onClick={() => onPick(q)}
										disabled={!c.on}
									>
										<span className="mt-0.5 shrink-0 opacity-60">
											<StepIcon
												name={qi === c.team_question ? 'users' : 'message-question'}
												className="h-4 w-4"
											/>
										</span>
										<span className="min-w-0">
											{qi === c.team_question && <span className={S.teamTag}>Agent team</span>}
											{q}
										</span>
									</button>
								))}
							</>
						)}
					</article>
				))}
			</div>
			{cards?.some((c) => c.questions.some((q) => /80% band/i.test(q))) && (
				<p className="mt-3 px-1 text-xs text-secondary">{BAND_NOTE}</p>
			)}
		</section>
	);
};
