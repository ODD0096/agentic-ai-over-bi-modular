// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useState, type ReactNode } from 'react';
import { ExplanationContent } from './ExplanationContent';
import { FormattedContent } from './FormattedContent';
import { GLASS } from './glass';
import { splitExecutive, summaryParts } from '@/lib/chat/executive';

export { splitExecutive };

/* The Chief of Staff's answer (product owner, 19 Nov 2026), in the Home look of the design system: the executive
   summary as a glass card led by its headline (the first sentence, in the data blue), the final chart directly under
   it, and the full explanation (tables and the intermediate charts) one click away. */

export const ExecutiveAnswer = ({
	summary,
	full,
	actions,
}: {
	summary: string;
	full: string;
	/** the answer's action row (copy, rate, …) */
	actions?: ReactNode;
}) => {
	const [open, setOpen] = useState(false);
	const { headline, rest, charts } = summaryParts(summary);
	return (
		<div className="flex justify-start">
			<div className="w-full max-w-[88%] space-y-3">
				<section className={`${GLASS} px-5 py-4`} aria-label="Executive summary">
					<p className="mb-2 text-[11px] font-medium uppercase tracking-[0.08em] text-[var(--ff-fg-muted)]">Executive summary</p>
					<div className="text-[18px] font-bold leading-snug text-[var(--ff-accent-text)] tabular-nums">
						<FormattedContent content={headline} />
					</div>
					{rest && (
						<div className="mt-2 whitespace-pre-wrap text-[15px] leading-relaxed text-[var(--ff-fg-2)] tabular-nums">
							<FormattedContent content={rest} />
						</div>
					)}
				</section>
				{charts.map((c, i) => (
					<div key={i}>
						<FormattedContent content={c} />
					</div>
				))}
				{full && (
					<button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
						className={`${GLASS} rounded-full px-4 py-1.5 text-sm font-medium text-[var(--ff-fg)] transition active:scale-[0.97]`}>
						{open ? 'Hide the full explanation' : 'Full explanation'}
					</button>
				)}
				{open && <div className="px-1"><ExplanationContent content={full} /></div>}
				{actions}
			</div>
		</div>
	);
};
