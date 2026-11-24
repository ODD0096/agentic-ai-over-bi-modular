/* The canonical project API (Step 04, auto_ontology/server/projects): the project wizard's templates, plan and create,
   and the Project Space's reads. The organisation and the person come from the session on the server; nothing here
   sends an authority field. */

import { call } from '@/components/work/api';
import type { Stage } from '@/components/work/types';

export type ReadinessState =
	| 'VERIFIED_READY'
	| 'PARTIAL'
	| 'MISSING'
	| 'STALE'
	| 'NOT_VERIFIED'
	| 'BLOCKED';

export type TemplateCard = {
	key: string;
	template_id: string;
	version: number;
	version_id: string;
	title: string;
	description: string | null;
	output: string | null;
	artifact_kind?: string | null;
	stage_count: number;
	gates: string[];
	startable_by_labels: string[];
	stages: {
		stage: string;
		steps: { key: string; title: string; role_label: string | null; gate: string | null }[];
	}[];
	can_start: boolean;
	code: 'NOT_AUTHORIZED' | 'NOT_CONFIGURED' | 'MISSING_ELIGIBLE_ROLES' | 'DATA_NOT_READY' | null;
	why_not: string | null;
	deliverable: string | null;
};

export type Candidate = { user_id: string; name: string; open_items: number };

export type Conflict = { kind: 'hard' | 'advisory'; code: string; message: string } | null;

export type PlanStep = {
	key: string;
	type: string;
	title: string;
	role: string | null;
	role_label: string | null;
	gate: { id: string; name: string } | null;
	scope_required: { level: string; entities: string[] };
	candidates: Candidate[];
	ineligible: { user_id: string; name: string; why: string | null }[];
	suggested_owner: string | null;
	why_suggested: string | null;
	owner: string | null;
	owner_name: string | null;
	assignment: 'person' | 'queue' | 'nobody';
	suggested_due: string;
	due: string;
	due_at: string | null;
	conflict: Conflict;
	due_conflict: Conflict;
	advisory: string | null;
	agents: { agent: string; label: string; when: string; authority: string }[];
};

export type ReadinessItem = {
	data_need: string;
	rows: number;
	state: ReadinessState;
	reason: string;
	product?: string;
	provenance?: string;
	certification?: string;
};

export type Readiness = {
	items: ReadinessItem[];
	start: {
		allowed: boolean;
		data_review_required: boolean;
		blockers: string[];
		policy: { id: string; allows_not_verified: boolean; text: string };
	};
	certification: {
		state: 'BLOCKED' | 'CERTIFIED';
		blocks: string[];
		reasons: string[];
		note: string;
	};
	badges: { id: string; label: string; detail: string }[];
	report: { ref: string; checker: string; generated_at: string; cutoff: string } | null;
};

export type Plan = {
	template: {
		key: string;
		template_id: string;
		version_id: string;
		version: number;
		hash: string;
		title: string;
		stage_count: number;
		gates: string[];
		output: string | null;
	};
	organisation: { tenant_id: string; name: string; resolved: string };
	creator: { user_id: string; name: string };
	project: { name: string; goal: string | null; fiscal_year: number | null; scope: string[] };
	entities: { entity_id: string; name: string; covered: boolean }[];
	closed_periods: string[];
	currency: string | null;
	cutoff: string | null;
	actuals_cutoff: string;
	lead: {
		user_id: string | null;
		name: string | null;
		source: string | null;
		candidates: { user_id: string; name: string; roles: string[] }[];
		error: { kind: string; message: string } | null;
	};
	readiness: Readiness;
	stages: { stage: string; steps: PlanStep[] }[];
	calendar: { timezone: string; source: string; note: string };
	blocking_errors: {
		kind: 'input' | 'data' | 'scope' | 'assignment' | 'deadline';
		step?: string;
		message: string;
	}[];
	advisory_warnings: string[];
	ai_suggestions: { available: boolean; note: string };
	on_create: string[];
	plan_hash: string;
	ready_to_create: boolean;
};

export type PlanInput = {
	template_key: string;
	name?: string;
	goal?: string;
	priority?: 'low' | 'normal' | 'high' | 'urgent';
	fiscal_year?: number;
	entity_scope?: string[];
	actuals_cutoff?: string;
	owners?: Record<string, string>;
	due?: Record<string, string>;
	project_lead?: string;
};

export type Created = {
	project_id: string;
	process_id: string;
	workspace_id: string | null;
	replayed: boolean;
	href: string;
	data_review_required?: boolean;
};

export type Lifecycle = {
	state: string;
	label: string;
	closable: boolean;
	reasons: string[];
	artifact_status: string | null;
};

export type Space = {
	project: {
		id: string;
		name: string;
		description: string;
		status: string;
		created_at: string;
		planned_end_at: string | null;
		module_refs: string[];
		lead: { id: string; name: string };
		creator: { id: string; name: string };
	};
	lifecycle: Lifecycle;
	process: {
		id: string;
		title: string;
		status: string;
		template: { id: string; title: string; version: number; version_id: string; hash: string };
		started_at: string;
		completed_at: string | null;
	} | null;
	stages: Stage[];
	workspace: {
		id: string;
		template_key: string;
		fiscal_year: number | null;
		actuals_cutoff: string | null;
		currency: string | null;
		scope: { entity_id: string; name: string }[];
		artifact: { kind?: string; ref?: string };
	} | null;
	data_review_required: boolean;
	certification: Readiness['certification'] | null;
	blockers: { id: string; title: string; blocked_reason: string | null }[];
	next: {
		id: string;
		title: string;
		due_at: string | null;
		owner_name: string | null;
		assignee_role: string | null;
		state: string;
	} | null;
	tabs: Tab[];
	default_tab: Tab;
	read_only: boolean;
	can_close: boolean;
};

export type Tab = 'overview' | 'work' | 'artifacts' | 'audit';

export type PeopleStep = {
	process_id: string;
	stage: string | null;
	key: string;
	title: string;
	type: string;
	role_label: string | null;
	gate: string | null;
	planned_owner: { id: string; name: string | null } | null;
	planned_due_at: string | null;
	eligible_now: { eligible: boolean; why: string[]; checked_at: string } | null;
	items: {
		id: string;
		title: string;
		state: string;
		due_at: string | null;
		owner: { id: string; name: string | null } | null;
		queue_role: string | null;
		blocked_reason: string | null;
		readiness: string;
		agent: { run_state: string; at: string } | null;
		assignments: {
			actor: string;
			actor_type: string;
			responsibility: string;
			assigned_by: string;
			assigned_at: string;
			revoked_at: string | null;
			reason: string | null;
		}[];
	}[];
	post_gate_review: string[];
	agents: { agent: string; label: string; when: string }[];
};

export type People = {
	lead: { id: string; name: string | null };
	creator: { id: string; name: string | null };
	steps: PeopleStep[];
	note: string;
};

export type Artifact = {
	type: string;
	ref: string | null;
	title?: string;
	status: string;
	hash?: string | null;
	empty?: string;
	provenance?: string;
	certification?: string;
	source?: string;
	published_at?: string | null;
	approved_at?: string | null;
	at?: string;
};

export type LedgerEvent = {
	id: number;
	event_type: string;
	actor_type: 'human' | 'agent' | 'system';
	actor_id: string;
	actor_name?: string;
	actor_role?: string | null;
	occurred_at: string;
	reason: string | null;
	work_item_id: string | null;
	correlation_id: string;
	category: 'business' | 'agent' | 'technical';
	ledger: 'verified' | 'failed' | 'unavailable';
	before_state: string | null;
	after_state: string | null;
};

export type Timeline = {
	events: LedgerEvent[];
	next: number | null;
	ledger: { ok: boolean; events: number; broken_at?: number } | null;
};

export type Outcomes = {
	lifecycle: Lifecycle;
	final_outcome: {
		artifact: Artifact | null;
		closed: { at: string; by: string | null; reason: string | null } | null;
		approval_chain: Decision[];
	};
	milestones: {
		key: string;
		label: string;
		recorded: boolean;
		at?: string;
		count?: number;
		detail?: string;
	}[];
	decisions: Decision[];
	agent_runs: {
		id: string;
		run_state: string;
		model: string | null;
		tool_policy_version: string | null;
		on_behalf_of_name: string | null;
		created_at: string;
		title: string;
		prompt_sha256: string | null;
		error: string | null;
	}[];
	failures: { id: number; type: string; at: string; reason: string | null; actor: string }[];
	downstream_note: string;
	export: { available: boolean; note: string };
};

export type Decision = {
	id: string;
	route_key: string;
	actor: string;
	rationale: string;
	decided_at: string;
	step_key: string | null;
	sent_back: boolean;
};

const post = <T>(path: string, body: unknown) =>
	call<T>(path, { method: 'POST', body: JSON.stringify(body) });

export const projectsApi = {
	templates: () => call<{ templates: TemplateCard[] }>('/projects/templates'),
	plan: (b: PlanInput) => post<Plan>('/projects/plan', b),
	create: (
		b: PlanInput & {
			template_version_id: string;
			plan_hash: string;
			accept_plan: boolean;
			idempotency_key: string;
		},
	) => post<Created>('/projects/create-from-template', b),
	space: (id: string) => call<Space>(`/projects/${encodeURIComponent(id)}/space`),
	people: (id: string) => call<People>(`/projects/${encodeURIComponent(id)}/people`),
	artifacts: (id: string) =>
		call<{ artifacts: Artifact[]; note: string }>(
			`/projects/${encodeURIComponent(id)}/artifacts`,
		),
	timeline: (id: string, kind: string, cursor?: number | null) =>
		call<Timeline>(
			`/projects/${encodeURIComponent(id)}/timeline?kind=${kind}&limit=30${cursor ? `&cursor=${cursor}` : ''}`,
		),
	outcomes: (id: string) => call<Outcomes>(`/projects/${encodeURIComponent(id)}/outcomes`),
	close: (id: string, reason: string) =>
		post<{ status: string }>(`/projects/${encodeURIComponent(id)}/close`, { reason }),
};
