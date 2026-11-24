// The Decision Optimization Engine (spec 02) as the browser reads it from /api/optimization/v1. Every figure is a
// field of a server result; the browser computes none.

export type OptState = {
	v1: boolean;
	solve: boolean;
	submit: boolean;
	widgets: boolean;
	status: string;
	permissions: string[];
	group_scope: boolean;
	currency: string;
};

export type CatalogObjective = {
	id: string;
	label: string;
	meaning?: string;
	maturity: string;
	availability: 'AVAILABLE' | 'NOT_ENABLED';
	gate?: string;
};

export type CatalogLever = {
	kind: string;
	label: string;
	consequence?: string;
	maturity: string;
	availability: 'AVAILABLE' | 'NOT_ENABLED';
	gate?: string;
};

export type Catalog = {
	objectives: CatalogObjective[];
	levers: CatalogLever[];
	constraints: { id: string; level: string; definition: string }[];
};

export type EligibilityRecord = {
	id: string;
	state: 'PENDING' | 'APPROVED' | 'REVOKED';
	lever_kind: string;
	entity_id: string;
	period_from: string;
	period_to: string;
	max_amount_per_month: number | null;
	max_share_pct: number | null;
	basis: string;
	label: string;
	evidence_ref: string;
	proposed_by: string;
	approved_by: string | null;
};

export type Eligibility = {
	entities: { id: string; name: string }[];
	records: EligibilityRecord[];
	version: string;
	approved: number;
	pending: number;
	can_propose: boolean;
	can_approve: boolean;
	rule: string;
};

export type Issue = { code: string; message: string };

export type Validation = {
	status: 'READY' | 'QUALIFIED' | 'BLOCKED';
	ready_to_solve: boolean;
	hard_blockers: Issue[];
	warnings: Issue[];
	missing: string[];
	label: string;
	eligible_values: number;
	horizon: {
		calculated: string[];
		reported_covered: string[];
		missing_reported: string[];
		window_label: string;
		objective_month: string;
	};
};

export type KpiRow = {
	kpi: string;
	label: string;
	unit: string;
	window_label: string;
	baseline: { covered: number | null };
	scenario: { covered: number | null };
	delta: { covered: number | null };
};

export type LeverValue = {
	kind: string;
	label: string;
	entity_id: string;
	entity: string;
	period: string;
	period_label: string;
	amount: number;
	target_period: string | null;
	eligibility_label: string | null;
	evidence_ref: string | null;
};

export type HeadroomEntity = {
	entity_id: string;
	entity: string;
	floor: number;
	baseline: { headroom: number; worst_period: string; status: string };
	candidate: { headroom: number; worst_period: string; status: string };
};

export type Verified = {
	window_label: string;
	kpis: KpiRow[];
	objectives: Record<string, { baseline: number; candidate: number }>;
	levers: LeverValue[];
	lever_totals: { capex_defer: number; discretionary_opex_reduce: number; total: number };
	headroom: {
		entities: HeadroomEntity[];
		facility: { cap: number; baseline_peak: number; candidate_peak: number };
		covenant: { limit: number | null; status: string };
	};
};

export type OptCandidate = {
	candidate_id: string;
	candidate_key: string;
	objective: string;
	objective_label: string | null;
	primary: boolean;
	status: 'VERIFIED' | 'BLOCKED' | 'NO_ACTION_REQUIRED' | 'DUPLICATE';
	dominated_by: string | null;
	duplicate_of: string | null;
	candidate_hash: string;
	receipt_hash: string;
	verdict: string;
	hard_failures: string[];
	qualifications: string[];
	verified: Verified;
	label: string;
};

export type Submission = {
	id: string;
	candidate_id: string;
	work_item_id: string;
	decision_owner: string;
	submitted_by: string;
	route: string | null;
};

export type OptRun = {
	run_id: string;
	problem_id: string;
	title: string;
	revision: number;
	project_id: string | null;
	baseline_id: string;
	run_status: string;
	solver_status: string;
	verification_status: string;
	optimality_claim: string;
	business_eligibility: string;
	outcome: string;
	freshness: { stale: boolean; reason: string | null };
	input_hash: string;
	result_hash: string;
	engine_version: string;
	solver_build: Record<string, string>;
	resource_usage: Record<string, number | string>;
	result: {
		qualifications: string[];
		horizon: Validation['horizon'];
		attempts: { objective: string; outcome: string; explanation: string | null }[];
	};
	candidates: OptCandidate[];
	submissions: Submission[];
	currency: string;
	disclosure: Record<string, string>;
};

export type Control = { id: string; level: string; status: string; detail: string };

export type Evidence = {
	candidate: OptCandidate & {
		receipt: { controls: Control[]; verdict: string; input_hash: string };
	};
};

export type Brief = {
	output: {
		verified_facts: { id: string; statement: string }[];
		comparative_impacts: { id: string; statement: string }[];
		risk_flags: string[];
		required_human_actions: string[];
	};
	verification: { status: string; claims: { id: string; label: string }[] };
	abstention_reason: string;
	note: string;
};
