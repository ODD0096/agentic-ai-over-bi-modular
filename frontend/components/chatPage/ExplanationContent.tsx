// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { type ReactNode } from 'react';
import { FormattedContent } from './FormattedContent';

/* The Chief of Staff's full explanation, read as the structure it is written in: headings, tables of figures, lists
   and paragraphs. Paragraphs, list items and ```chart fences go through the chat's own formatter (bold, links and the
   OpenUI charts); a table's cells are shown exactly as written, figures right-aligned. Nothing is computed here. */

type Block =
	| { kind: 'heading'; text: string }
	| { kind: 'table'; head: string[]; rows: string[][] }
	| { kind: 'list'; items: string[] }
	| { kind: 'text'; text: string };

const cells = (line: string) => line.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
const isRule = (line: string) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(line);
const HEADING = /^\s*(#{1,4}\s+(.+)|\*\*([^*]+)\*\*:?|\*([^*]+)\*:?)\s*$/;

export function blocks(content: string): Block[] {
	const out: Block[] = [];
	const lines = content.split('\n');
	let text: string[] = [];
	const flush = () => {
		if (text.join('').trim()) out.push({ kind: 'text', text: text.join('\n').trim() });
		text = [];
	};
	for (let i = 0; i < lines.length; i += 1) {
		const line = lines[i];
		if (/^\s*```/.test(line)) {
			// a fence (a chart) stays whole for the formatter
			const start = i;
			for (i += 1; i < lines.length && !/^\s*```/.test(lines[i]); i += 1);
			text.push(...lines.slice(start, i + 1));
			continue;
		}
		if (/^\s*\|/.test(line)) {
			flush();
			const rows: string[] = [];
			for (; i < lines.length && /^\s*\|/.test(lines[i]); i += 1) rows.push(lines[i]);
			i -= 1;
			const body = rows.filter((r) => !isRule(r)).map(cells);
			out.push({ kind: 'table', head: body[0] ?? [], rows: body.slice(1) });
			continue;
		}
		if (/^\s*[-•]\s+/.test(line)) {
			flush();
			const items: string[] = [];
			for (; i < lines.length && /^\s*[-•]\s+/.test(lines[i]); i += 1) items.push(lines[i].replace(/^\s*[-•]\s+/, ''));
			i -= 1;
			out.push({ kind: 'list', items });
			continue;
		}
		const h = HEADING.exec(line);
		if (h) {
			flush();
			out.push({ kind: 'heading', text: (h[2] ?? h[3] ?? h[4] ?? '').trim() });
			continue;
		}
		text.push(line);
	}
	flush();
	return out;
}

const numeric = (s: string) => /^[-+−]?[\d.,]+\s*%?$/.test(s.replace(/[()]/g, ''));

export const ExplanationContent = ({ content }: { content: string }) => {
	const parts: ReactNode[] = blocks(content).map((b, i) => {
		if (b.kind === 'heading') return <h4 key={i} className="mb-1 mt-4 text-sm font-semibold">{b.text}</h4>;
		if (b.kind === 'list')
			return (
				<ul key={i} className="my-1 list-disc space-y-1 pl-5 text-sm">
					{b.items.map((it, j) => <li key={j}><FormattedContent content={it} /></li>)}
				</ul>
			);
		if (b.kind === 'table')
			return (
				<div key={i} className="my-2 overflow-x-auto">
					<table className="w-full border-collapse text-sm">
						<thead>
							<tr>{b.head.map((c, j) => <th key={j} className="border-b border-[var(--ff-border)] px-2 py-1.5 text-left text-xs font-medium text-secondary">{c}</th>)}</tr>
						</thead>
						<tbody>
							{b.rows.map((r, j) => (
								<tr key={j}>
									{r.map((c, k) => (
										<td key={k} className={`border-b border-[var(--ff-border-subtle)] px-2 py-1.5 ${k > 0 && numeric(c) ? 'text-right tabular-nums' : ''}`}>{c.replace(/\*\*/g, '')}</td>
									))}
								</tr>
							))}
						</tbody>
					</table>
				</div>
			);
		return <div key={i} className="my-1 whitespace-pre-wrap text-sm leading-relaxed"><FormattedContent content={b.text} /></div>;
	});
	return <div>{parts}</div>;
};
