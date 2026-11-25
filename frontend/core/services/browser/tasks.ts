// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/* Calls to /api/agent-tasks (relayed to the Python API with the caller's identity). */

import type { NewTask, Task, TaskDetail, TaskList } from '@components/tasks/types';
import { failText } from '@lib/failText';
import { sendHttpRequest } from '@core/http/client';

async function call<T>(path: string, init?: RequestInit): Promise<T> {
	const res = await sendHttpRequest(`/api/agent-tasks${path}`, {
		...init,
		headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
		cache: 'no-store',
	});
	if (!res.ok) {
		const d = (await res.json().catch(() => ({}))) as { detail?: unknown };
		throw new Error(typeof d.detail === 'string' ? d.detail : failText(res.status));
	}
	return res.json() as Promise<T>;
}

export const tasksApi = {
	list: (scope: 'mine' | 'agent' | 'all' = 'mine') => call<TaskList>(`?scope=${scope}`),
	get: (id: number) => call<TaskDetail>(`/${id}`),
	create: (t: NewTask) => call<Task>('', { method: 'POST', body: JSON.stringify(t) }),
	patch: (
		id: number,
		body: Partial<
			Pick<Task, 'title' | 'description' | 'status' | 'priority' | 'labels' | 'assignee'>
		>,
	) => call<Task>(`/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
	remove: (id: number) => call<{ deleted: number }>(`/${id}`, { method: 'DELETE' }),
	run: (id: number) => call<Task>(`/${id}/run`, { method: 'POST' }),
	stop: (id: number) => call<Task>(`/${id}/stop`, { method: 'POST' }),
	approve: (id: number) => call<Task>(`/${id}/approve`, { method: 'POST' }),
	changes: (id: number, body: string) =>
		call<Task>(`/${id}/changes`, { method: 'POST', body: JSON.stringify({ body }) }),
	comment: (id: number, body: string) =>
		call<{ ok: boolean }>(`/${id}/comments`, {
			method: 'POST',
			body: JSON.stringify({ body }),
		}),
};

/** "3m", "2h", "5d" — how long ago, as an overview shows it. */
export function ago(iso: string | null | undefined): string {
	if (!iso) return '';
	const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
	if (s < 60) return 'now';
	if (s < 3600) return `${Math.floor(s / 60)}m`;
	if (s < 86400) return `${Math.floor(s / 3600)}h`;
	if (s < 86400 * 30) return `${Math.floor(s / 86400)}d`;
	return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
}
