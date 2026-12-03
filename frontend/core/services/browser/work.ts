// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/* Calls to the Work API (relayed with the caller's identity; the API decides what they may do). */

import type {
	WorkNotification,
	AuditEvent,
	ChatMessage,
	Context,
	DocHit,
	DocLink,
	EvidenceLedger,
	ForecastCard,
	HomeOverview,
	ItemList,
	Option,
	PackageView,
	ProcessSummary,
	ProcessView,
	Project,
	QueueEntry,
	Startable,
	StepView,
	WorkItem,
} from '@components/work/types';
import { failText } from '@lib/failText';
import { sendHttpRequest } from '@core/http/client';

/** Admin → AI Cockpit: the Prioritization column's widget catalogue (what the organisation may use) and its list. */
export type MyWidgetsView = {
	version: number;
	catalogue: HomeWidgetsView['catalogue'];
	widgets: string[];
	follows_organisation: boolean;
	organisation: string[];
	is_admin: boolean;
};

export type HomeWidgetsView = {
	version: number;
	catalogue: {
		id: string;
		title: string;
		description: string;
		requires: string | null;
		default: boolean;
		/** switched on in the organisation's widget library (Admin only) */
		on?: boolean;
		/** an approved forecast as a widget (`forecast:<prediction>`), with its card for the preview */
		kind?: 'forecast';
		spec_id?: number;
		card?: ForecastCard | null;
	}[];
	widgets: string[];
	is_default: boolean;
	default: string[];
};

/** One step of a template as the New workflow wizard previews it (templates.plan; nobody is assigned yet). */
export type PlanStep = {
	key: string;
	type: string;
	title: string;
	role: string | null;
	role_label: string | null;
	gate: { id: string; name: string } | null;
	agent_prepares: boolean;
	/** only on another branch (a failed check, a later route) */
	conditional: boolean;
	excludes: string[];
	/** who would get it now: one person, a role's shared queue, nobody, the starter, a person named in the setup */
	assignment: {
		kind: 'person' | 'queue' | 'nobody' | 'excluded' | 'starter' | 'setup' | 'system' | 'agent';
		names: string[];
		setup_field: string | null;
	};
};

/** A template a person may (or may not) start, with its plan (GET /processes/startable). */
export type StartablePlan = Startable & {
	startable_by_labels: string[];
	why_not: string | null;
	/** made elsewhere: a Budgeting & FP&A workspace has its own wizard */
	start_via: 'fpa_workspace' | null;
	template_key?: string | null;
	stages: { stage: string; conditional: boolean; steps: PlanStep[] }[];
	stage_count: number;
	gates: { id: string; name: string }[];
	role_holders: Record<string, string[]>;
};

/** An API refusal, with what the API said: a message, form errors or the gates that failed. */
export class WorkError extends Error {
	status: number;
	code?: string;
	errors?: string[];
	gates?: { name: string; label: string; ok: boolean; detail: string }[];
	constructor(status: number, detail: unknown) {
		const d = (detail ?? {}) as {
			message?: string;
			code?: string;
			errors?: string[];
			gates?: WorkError['gates'];
		};
		super(typeof detail === 'string' ? detail : (d.message ?? failText(status)));
		this.status = status;
		if (typeof detail !== 'string') {
			this.code = d.code;
			this.errors = d.errors;
			this.gates = d.gates;
		}
	}
}

export async function call<T>(path: string, init?: RequestInit): Promise<T> {
	const res = await sendHttpRequest(`/api${path}`, {
		...init,
		headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
		cache: 'no-store',
	});
	if (!res.ok) {
		const d = (await res.json().catch(() => ({}))) as { detail?: unknown };
		throw new WorkError(res.status, d.detail);
	}
	return res.json() as Promise<T>;
}

const post = <T>(path: string, body: unknown = {}) =>
	call<T>(path, { method: 'POST', body: JSON.stringify(body) });
const put = <T>(path: string, body: unknown = {}) =>
	call<T>(path, { method: 'PUT', body: JSON.stringify(body) });
const qs = (o: Record<string, string | number | boolean | null | undefined>) => {
	const p = new URLSearchParams();
	for (const [k, v] of Object.entries(o))
		if (v !== null && v !== undefined && v !== '') p.set(k, String(v));
	const s = p.toString();
	return s ? `?${s}` : '';
};

export const workApi = {
	home: () => call<HomeOverview>('/home/overview'),
	list: (f: {
		scope?: string;
		state?: string;
		module?: string;
		priority?: number | null;
		readiness?: string;
		q?: string;
		process_id?: string;
		project_id?: string;
	}) => call<ItemList>(`/work/items${qs(f)}`),
	queue: (f: { scope?: string; module?: string; q?: string }) =>
		call<{ queue: QueueEntry[]; total: number }>(`/work/cockpit-queue${qs(f)}`),
	item: (id: string) =>
		call<{ item: WorkItem; step: StepView | null }>(`/work/items/${encodeURIComponent(id)}`),
	create: (b: Record<string, unknown>) => post<WorkItem>('/work/items', b),
	transition: (id: string, to: string, expected_version: number, reason?: string) =>
		post<WorkItem>(`/work/items/${id}/transition`, { to, expected_version, reason }),
	assign: (id: string, to: string, reason: string, expected_version: number) =>
		post<WorkItem>(`/work/items/${id}/assign`, { to, reason, expected_version }),
	claim: (id: string, expected_version: number) =>
		post<WorkItem>(`/work/items/${id}/claim`, { expected_version }),
	snooze: (id: string, until: string, reason: string, expected_version: number) =>
		post<WorkItem>(`/work/items/${id}/snooze`, { until, reason, expected_version }),
	prepare: (id: string) =>
		post<{ unchanged: boolean; message?: string }>(`/work/items/${id}/prepare`),
	comments: (id: string) =>
		call<{
			comments: {
				id: number;
				author_id: string;
				actor_name?: string;
				actor_role?: string | null;
				body: string;
				created_at: string;
			}[];
		}>(`/work/items/${id}/comments`),
	comment: (id: string, body: string) => post(`/work/items/${id}/comments`, { body }),
	package: (id: string) =>
		call<PackageView>(`/work/items/${encodeURIComponent(id)}/decision-package`),
	decide: (
		id: string,
		b: {
			option_id?: string;
			option_key?: string;
			decision_package_id?: string;
			rationale: string;
			expected_work_item_version: number;
			idempotency_key: string;
		},
	) =>
		post<{
			decision: { id: string };
			next_step: string;
			manifest_hash: string;
			replayed: boolean;
		}>(`/work/items/${id}/decision`, b),
	alternative: (id: string, ask: string) =>
		post<Option>(`/work/items/${id}/alternatives`, { ask }),
	requestEvidence: (id: string, what: string, ask?: string) =>
		post<WorkItem>(`/work/items/${id}/request-evidence`, { what, ask }),
	escalate: (id: string, to: string, reason: string) =>
		post(`/work/items/${id}/escalate`, { to, reason }),
	context: (id: string) => call<Context>(`/work/items/${encodeURIComponent(id)}/context`),
	evidence: (id: string) =>
		call<EvidenceLedger>(`/work/items/${encodeURIComponent(id)}/evidence`),
	documents: (id: string) =>
		call<{ documents: DocLink[]; relations: { id: string; label: string }[] }>(
			`/work/items/${encodeURIComponent(id)}/documents`,
		),
	searchDocs: (id: string, q: string) =>
		call<{ hits: DocHit[] }>(`/work/items/${id}/documents/search${qs({ q })}`),
	link: (
		id: string,
		document_id: string,
		relation: string,
		note: string,
		content_hash?: string,
	) => post(`/work/items/${id}/documents/link`, { document_id, relation, note, content_hash }),
	relevance: (linkId: number, relevance: string, reason: string) =>
		post(`/work/documents/links/${linkId}/relevance`, { relevance, reason }),
	audit: (id: string, actor_type?: string) =>
		call<{ events: AuditEvent[]; next: number | null; legacy: boolean }>(
			`/work/items/${encodeURIComponent(id)}/audit${qs({ actor_type })}`,
		),
	preview: (evidenceId: string) =>
		call<Record<string, unknown>>(`/evidence/${evidenceId}/preview`),
	chatHistory: (id: string) =>
		call<{ messages: ChatMessage[] }>(`/work/items/${id}/conversations`),
	chat: (id: string, message: string) => post<ChatMessage>(`/work/items/${id}/chat`, { message }),
	manifest: (decisionId: string) =>
		call<Record<string, unknown>>(`/decisions/${decisionId}/evidence-manifest`),
	dossier: (decisionId: string) =>
		post<Record<string, unknown>>(`/decisions/${decisionId}/dossier-export`),
	notificationsRead: () => post('/work/notifications/read'),
	// H5 FF-H5-01: the person's own in-app notifications (the bell), each with where it opens
	notifications: () =>
		call<{ notifications: WorkNotification[]; unread: number }>('/work/notifications'),
	notificationRead: (id: number) => post(`/work/notifications/read${qs({ id })}`),
	notificationsReadHref: (href: string) => post(`/work/notifications/read${qs({ href })}`),
	// processes and projects
	processes: (project_id?: string) =>
		call<{ processes: ProcessSummary[]; startable: Startable[] }>(
			`/processes${qs({ project_id })}`,
		),
	startable: () => call<{ startable: StartablePlan[] }>('/processes/startable'),
	startProcess: (b: {
		template_id: string;
		title: string;
		setup: Record<string, unknown>;
		project_id?: string | null;
	}) => post<{ id: string }>('/processes', b),
	process: (id: string) => call<ProcessView>(`/processes/${id}/context`),
	submitStep: (
		processId: string,
		stepId: string,
		data: Record<string, unknown>,
		expected_version: number,
	) => post(`/processes/${processId}/steps/${stepId}/submit`, { data, expected_version }),
	projects: () => call<{ projects: Project[] }>('/projects'),
	project: (id: string) =>
		call<{
			project: Project;
			processes: ProcessSummary[];
			items: WorkItem[];
			decisions: {
				id: string;
				work_item_id: string;
				route_key: string;
				actor_id: string;
				/** the person's name (or the agent's), never the raw id (UI/UX audit PR1) */
				actor_name?: string;
				actor_role?: string | null;
				rationale: string;
				decided_at: string;
			}[];
		}>(`/projects/${id}`),
	createProject: (b: Record<string, unknown>) => post<Project>('/projects', b),
	// admin
	templates: () => call<Record<string, unknown>>('/admin/processes/templates'),
	template: (id: string) => call<Record<string, unknown>>(`/admin/processes/templates/${id}`),
	adopt: (module_id: string, file: string) =>
		post<{ id: string }>('/admin/processes/templates', { module_id, file }),
	newTemplate: (definition: Record<string, unknown>) =>
		post<{ id: string }>('/admin/processes/templates', { definition }),
	saveDraft: (id: string, definition: Record<string, unknown>, draft_rev: number) =>
		put<{ draft_rev: number }>(`/admin/processes/templates/${id}/draft`, {
			definition,
			draft_rev,
		}),
	validate: (id: string, definition?: Record<string, unknown>) =>
		post<{ ok: boolean; errors: string[]; warnings: string[]; hash: string }>(
			`/admin/processes/templates/${id}/validate`,
			{ definition },
		),
	simulate: (
		id: string,
		scenario: Record<string, unknown>,
		definition?: Record<string, unknown>,
	) =>
		post<{
			ok: boolean;
			errors?: string[];
			trace: Record<string, unknown>[];
			warnings?: string[];
		}>(`/admin/processes/templates/${id}/simulate`, { scenario, definition }),
	publish: (id: string, reason: string, draft_rev: number) =>
		post(`/admin/processes/templates/${id}/publish`, { reason, draft_rev }),
	retire: (id: string, reason: string) =>
		post(`/admin/processes/templates/${id}/retire`, { reason }),
	homeWidgets: () => call<HomeWidgetsView>('/admin/home-widgets'),
	setWidgetLibrary: (off: string[], reason: string) =>
		put<HomeWidgetsView>('/admin/home-widgets/library', { off, reason }),
	myWidgets: () => call<MyWidgetsView>('/me/home-widgets'),
	setMyWidgets: (widgets: string[]) => put<MyWidgetsView>('/me/home-widgets', { widgets }),
	resetMyWidgets: () => post<MyWidgetsView>('/me/home-widgets/reset'),
	setHomeWidgets: (widgets: string[], reason: string) =>
		put<HomeWidgetsView>('/admin/home-widgets', { widgets, reason }),
	roles: () =>
		call<{
			people: (Record<string, unknown> & {
				id: string;
				name: string;
				email: string;
				roles: string[];
			})[];
			roles: { id: string; label: string; permissions: string[] }[];
			me: string;
		}>('/admin/work-roles'),
	setRole: (user_id: string, role: string, on: boolean, reason: string) =>
		put('/admin/work-roles', { user_id, role, on, reason }),
	policies: () =>
		call<{
			policies: {
				kind: string;
				scope_key: string;
				version: number;
				config: Record<string, unknown>;
				reason: string;
				set_by: string;
				set_at: string;
			}[];
			agent_modes: string[];
			/** the mode without a saved policy (ASSIST since the screen audit of 20 Nov 2026) */
			default_agent_mode?: string;
			/** saved choices less restrictive than the default, and a missing evidence baseline */
			flags?: { kind: string; scope_key: string; version: number; message: string }[];
			modules: string[];
			relations: string[];
		}>('/admin/work-policies'),
	setPolicy: (kind: string, scope_key: string, config: Record<string, unknown>, reason: string) =>
		put('/admin/work-policies', { kind, scope_key, config, reason }),
	monitor: () => call<Record<string, unknown>>('/admin/work-monitor'),
	auditLog: (type?: string, cursor?: number | null) =>
		call<{ events: AuditEvent[]; next: number | null }>(
			`/admin/work-audit${qs({ type, cursor })}`,
		),
};

/** A fresh key for one decision attempt: the same click sent twice records one decision (AC-21). */
export function idempotencyKey(): string {
	if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID();
	return `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}
