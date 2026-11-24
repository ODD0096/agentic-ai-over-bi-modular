// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/* How a Chief of Staff answer is read (components/chatPage/ExecutiveAnswer.tsx): the executive summary, its headline
   and the final chart written right after it, and the full explanation. */

const HEAD = /^\s*\**executive summary:?\**\s*/i;
const FULL = /\n#{1,3}\s*full explanation\s*\n/i;
const CHART = /```chart(?:-carousel)?[^\n]*\n[\s\S]*?```/g;
const FIRST_SENTENCE = /^([\s\S]+?[.!?])\s+(?=[A-Z(*`])/;

/** The summary and the full explanation of an answer that starts with "Executive summary:", else null. */
export function splitExecutive(content: string): { summary: string; full: string } | null {
	if (!HEAD.test(content)) return null;
	const body = content.replace(HEAD, '');
	const m = FULL.exec(body);
	return m ? { summary: body.slice(0, m.index).trim(), full: body.slice(m.index + m[0].length).trim() } : { summary: body.trim(), full: '' };
}

/** The summary's text and the chart blocks written in it (the final chart goes under the card, not inside it). */
export function summaryParts(summary: string): { headline: string; rest: string; charts: string[] } {
	const charts = summary.match(CHART) ?? [];
	const text = summary.replace(CHART, '').trim();
	const m = FIRST_SENTENCE.exec(text);
	return m ? { headline: m[1].trim(), rest: text.slice(m[0].length).trim(), charts } : { headline: text, rest: '', charts };
}
