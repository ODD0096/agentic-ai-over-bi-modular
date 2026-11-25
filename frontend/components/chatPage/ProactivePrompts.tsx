// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useEffect, useState } from 'react';
import { AgentAvatar, DEFAULT_AGENT_LOOK } from '@components/personal/agents';
import { chatBrowserService } from '@core/services/browser/chatBrowser';


/* At the top of the chat (product owner, 19 Nov 2026): what the Chief of Staff noticed by itself — the largest
   movements in the organisation's KPIs, worst first — each with a recommendation to hand to it in one click. The
   sentence and how it is derived come from the API; nothing is computed here. */

type Item = { severity: string; title: string; headline: string; derived: string; href: string | null; prompt: string };

const TONE: Record<string, string> = {
	high: 'border-[var(--ff-bad-border)]',
	medium: 'border-[var(--ff-warn-border)]',
	low: 'border-[var(--ff-border)]',
};

export const ProactivePrompts = ({ onAsk }: { onAsk: (prompt: string) => void }) => {
	const [items, setItems] = useState<Item[]>([]);
	const [hidden, setHidden] = useState(false);
	// on a phone the cards would fill the screen: one line that opens them
	const [openOnPhone, setOpenOnPhone] = useState(false);
	useEffect(() => {
		let live = true;
		chatBrowserService.getProactivePrompts()
			.then((r) => (r.ok ? r.json() : { items: [] }))
			.then((b: { items?: Item[] }) => live && setItems(b.items ?? []))
			.catch(() => {});
		return () => {
			live = false;
		};
	}, []);
	if (hidden || items.length === 0) return null;
	return (
		<section className="mx-auto w-full max-w-3xl px-4 pt-2" aria-label="Noticed by the Chief of Staff">
			<div className="mb-1.5 flex items-center gap-2 text-xs text-secondary">
				<AgentAvatar look={DEFAULT_AGENT_LOOK} size={20} />
				<button type="button" className="md:pointer-events-none" aria-expanded={openOnPhone} onClick={() => setOpenOnPhone(!openOnPhone)}>
					Noticed in your figures <span className="md:hidden">({items.length}) {openOnPhone ? '▴' : '▾'}</span>
				</button>
				<button type="button" className="ms-auto" onClick={() => setHidden(true)} aria-label="Hide what was noticed">✕</button>
			</div>
			<ul className={`${openOnPhone ? 'flex' : 'hidden'} flex-col gap-1.5 md:flex md:flex-row md:flex-wrap`}>
				{items.map((it) => (
					<li key={it.headline} className={`flex min-w-0 items-center gap-2 rounded-full border bg-[var(--ff-surface)] py-1 pl-3 pr-1 md:max-w-[49%] ${TONE[it.severity] ?? TONE.low}`}
						title={it.derived}>
						<span className="min-w-0 truncate text-xs"><span className="text-secondary">{it.title} · </span>{it.headline}</span>
						<button type="button" onClick={() => onAsk(it.prompt)}
							className="shrink-0 rounded-full border border-[var(--ff-accent-border)] px-2 py-0.5 text-[11px] text-[var(--ff-accent-text)]">
							Explain
						</button>
					</li>
				))}
			</ul>
		</section>
	);
};
