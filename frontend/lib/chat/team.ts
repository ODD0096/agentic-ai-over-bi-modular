// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { TeamAgent, TeamEvent } from '@/types/chat';

/** The team's picture, updated by one stream event (the same rules as the backend's crew.fold). */
export function foldTeam(prev: TeamAgent[], e: TeamEvent): TeamAgent[] {
	if (e.type === 'agent_plan') {
		const have = new Set(prev.map((a) => a.id));
		const added = e.agents
			.filter((a) => !have.has(a.id))
			.map((a) => ({ ...a, status: 'selected' as const, summary: '', ms: 0, tokens: 0, tools: [], steps: [] }));
		return [...prev, ...added];
	}
	if (e.type === 'agent') {
		return prev.map((a) =>
			a.id === e.id
				? {
						...a,
						status: e.status,
						summary: e.summary ?? a.summary,
						ms: e.ms ?? a.ms,
						tokens: e.tokens ?? a.tokens,
						tools: e.tools ?? a.tools,
					}
				: a,
		);
	}
	if (e.type === 'subtask') {
		return prev.map((a) =>
			a.id === e.agent
				? {
						...a,
						subtasks: a.subtasks.map((s) =>
							s.index === e.index ? { ...s, status: e.status, result: e.result || s.result } : s,
						),
					}
				: a,
		);
	}
	if (e.type === 'tool_step' && e.agent) {
		return prev.map((a) => {
			if (a.id !== e.agent) return a;
			const i = a.steps.findIndex((s) => s.id === e.id);
			const steps = i === -1 ? [...a.steps, e] : a.steps.map((s, j) => (j === i ? e : s));
			return { ...a, steps };
		});
	}
	return prev;
}
