// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/* Client calls for Canvas, Pages and Spaces (relayed to the API with the caller's identity). */

import type { AgentLook } from '@components/personal/agents';
import { canvasBrowserService } from '@core/services/browser/canvas';
import { sendHttpRequest } from '@core/http/client';

export type Role = 'owner' | 'editor' | 'viewer';
export type AgentInfo = { name: string; look: AgentLook | null };
export type Person = { id: string; name: string; email: string; image: string | null };
export type SpaceSummary = {
	id: number;
	name: string;
	icon: string;
	personal: boolean;
	role: Role;
	pages: number;
	members: number;
	last_edit: string | null;
	updated_at: string;
};
export type PageSummary = {
	id: number;
	title: string;
	space_id: number;
	space_name?: string;
	personal?: boolean;
	role?: Role;
	updated_at: string;
	excerpt?: string;
	updated_by_name?: string;
};
export type Member = {
	user_id: string;
	role: Role;
	name: string;
	email: string;
	image: string | null;
};
export type SpaceDetail = {
	space: { id: number; name: string; icon: string; personal: boolean; created_by: string };
	role: Role;
	members: Member[];
	pages: PageSummary[];
};
export type PageDetail = {
	page: {
		id: number;
		space_id: number;
		title: string;
		created_by: string;
		created_at: string;
		updated_at: string;
	};
	space: { id: number; name: string; personal: boolean };
	role: Role;
	can_edit: boolean;
	me: Person;
	agent: AgentInfo;
};
export type MentionRef = { kind: 'person' | 'agent' | 'date'; id: string; name: string };
export type Comment = {
	id: number;
	page_id: number;
	thread_id: number | null;
	author_kind: 'user' | 'agent';
	author_id: string;
	author_name: string;
	body: string;
	mentions: MentionRef[];
	status: 'open' | 'resolved';
	action: {
		type: 'rewrite';
		before: string;
		after: string;
		mark_id: string;
		status: 'applied' | 'undone';
	} | null;
	created_at: string;
};
export type Thread = {
	id: number;
	mark_id: string;
	anchor_text: string;
	status: 'open' | 'resolved';
	created_at: string;
	comments: Comment[];
};
export type AgentReply = {
	kind: 'rewrite' | 'answer' | 'write';
	text: string;
	grounded: boolean;
	ungrounded_numbers: string[];
	agent: AgentInfo;
	comment?: Comment;
};
export type MentionItem = {
	id: number;
	page_id: number;
	thread_id: number;
	author_name: string;
	author_kind: string;
	body: string;
	created_at: string;
	page_title: string;
	space_name: string;
};

export class CanvasError extends Error {
	constructor(
		message: string,
		public status: number,
	) {
		super(message);
	}
}

async function call<T>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
	const res = await sendHttpRequest(`/api/canvas/${path}`, {
		method: init.method ?? 'GET',
		headers: init.body === undefined ? undefined : { 'Content-Type': 'application/json' },
		body: init.body === undefined ? undefined : JSON.stringify(init.body),
		cache: 'no-store',
	});
	if (!res.ok) {
		const d = (await res.json().catch(() => ({}))) as { detail?: unknown; error?: unknown };
		const msg =
			typeof d.detail === 'string'
				? d.detail
				: typeof d.error === 'string'
					? d.error
					: `The request failed (${res.status})`;
		throw new CanvasError(msg, res.status);
	}
	return res.json() as Promise<T>;
}

export const canvasApi = {
	me: () =>
		call<{ personal_space_id: number; spaces: SpaceSummary[]; me: Person; agent: AgentInfo }>(
			'me',
		),
	myCanvas: () => call<PageSummary>('me/canvas', { method: 'POST' }),
	createSpace: (name: string) =>
		call<{ id: number }>('spaces', { method: 'POST', body: { name } }),
	space: (id: number, q = '') =>
		call<SpaceDetail>(`spaces/${id}${q ? `?q=${encodeURIComponent(q)}` : ''}`),
	renameSpace: (id: number, name: string) =>
		call(`spaces/${id}`, { method: 'PATCH', body: { name } }),
	deleteSpace: (id: number) => call(`spaces/${id}`, { method: 'DELETE' }),
	setMember: (id: number, user_id: string, role: Role) =>
		call(`spaces/${id}/members`, { method: 'PUT', body: { user_id, role } }),
	removeMember: (id: number, user_id: string) =>
		call(`spaces/${id}/members/${encodeURIComponent(user_id)}`, { method: 'DELETE' }),
	people: () => call<Person[]>('people'),
	pages: (q = '') => call<PageSummary[]>(`pages${q ? `?q=${encodeURIComponent(q)}` : ''}`),
	createPage: (spaceId: number, title = 'Untitled') =>
		call<PageSummary>(`spaces/${spaceId}/pages`, { method: 'POST', body: { title } }),
	page: (id: number) => call<PageDetail>(`pages/${id}`),
	patchPage: (id: number, body: { title?: string; space_id?: number }) =>
		call<PageSummary>(`pages/${id}`, { method: 'PATCH', body }),
	deletePage: (id: number) => call(`pages/${id}`, { method: 'DELETE' }),
	threads: (pageId: number) => call<Thread[]>(`pages/${pageId}/comments`),
	comment: (
		pageId: number,
		body: {
			thread_id?: number;
			mark_id?: string;
			anchor_text?: string;
			body: string;
			mentions: MentionRef[];
		},
	) => call<Comment>(`pages/${pageId}/comments`, { method: 'POST', body }),
	patchComment: (
		id: number,
		body: { status?: 'open' | 'resolved'; body?: string; action_status?: 'applied' | 'undone' },
	) => call<Comment>(`comments/${id}`, { method: 'PATCH', body }),
	deleteComment: (id: number) => call(`comments/${id}`, { method: 'DELETE' }),
	mentions: () => call<MentionItem[]>('mentions'),
	agent: (
		pageId: number,
		body: {
			mode: 'auto' | 'rewrite' | 'answer' | 'write';
			instruction: string;
			selection?: string;
			thread_id?: number;
			mark_id?: string;
		},
	) => call<AgentReply>(`pages/${pageId}/agent`, { method: 'POST', body }),
};

export async function collabToken(
	pageId: number,
): Promise<{ token: string; url: string; can_edit: boolean; name: string }> {
	const res = await canvasBrowserService.getCollaborationToken(pageId);
	if (!res.ok) throw new CanvasError('This page cannot be opened', res.status);
	return res.json();
}

/** A stable colour per person for carets and avatars (house palette). */
const COLOURS = [
	'#5e6ad2',
	'#0E7C66',
	'#C4113A',
	'#B35C00',
	'#1F5FD1',
	'#7A2E8E',
	'#2F8A00',
	'#9C5B00',
];
export function colourOf(id: string): string {
	let h = 0;
	for (const ch of id) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
	return COLOURS[h % COLOURS.length];
}

export const initials = (name: string) =>
	name
		.replace(/@.*$/, '')
		.split(/[\s._-]+/)
		.filter(Boolean)
		.slice(0, 2)
		.map((w) => w[0]?.toUpperCase() ?? '')
		.join('') || '?';

export function timeAgo(iso: string): string {
	const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
	if (s < 60) return 'just now';
	if (s < 3600) return `${Math.floor(s / 60)}m`;
	if (s < 86400) return `${Math.floor(s / 3600)}h`;
	return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
}
