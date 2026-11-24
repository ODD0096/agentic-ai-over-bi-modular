// Target Processing (Step 06) as the API returns it (/api/targets/v1). Amounts are decimal strings in currency units;
// a missing target is null, never zero.

export type TargetStatus =
	| 'DRAFT'
	| 'CALCULATED'
	| 'READY_FOR_REVIEW'
	| 'SUBMITTED_TO_G1'
	| 'RETURNED_FOR_REWORK'
	| 'APPROVED_FOR_BUDGET_SUBMISSIONS'
	| 'SUPERSEDED'
	| 'STALE';

export type Action = { allowed: boolean; why: string | null };

export type AllocationChild = {
	bu_id: string;
	entity_id: string | null;
	name: string;
	weight: string | null;
	value: string;
};

export type Allocation = {
	metric_id: string;
	method: string;
	method_label: string;
	group_value: string;
	children: AllocationChild[];
	excluded: { bu_id: string; name: string; reason: string }[];
	group_adjustment: { amount: string; reason: string; source: string } | null;
	sum_children: string;
	residual: string;
	rationale: string | null;
	warnings: string[];
};

export type Target = {
	metric_id: string;
	label: string;
	headline: boolean;
	value: string | null;
	value_status: 'PROPOSED' | 'MISSING';
	unit: string;
	currency: string | null;
	basis: string;
	aggregation: 'SUM_FLOW' | 'LAST_STOCK' | 'WEIGHTED_RATIO';
	rationale: string | null;
	zero_attested: string | null;
	allocation: Allocation | null;
	allocation_state: string;
};

export type ComparisonRow = {
	basis: string;
	label: string;
	value: string | null;
	status: 'AVAILABLE' | 'DATA_MISSING' | 'REFERENCE';
	delta: string | null;
	growth_pct: number | null;
	favourable: boolean | null;
	comparable_as_annual: boolean;
	note: string | null;
};

export type Comparison = {
	metric_id: string;
	label: string;
	value: string | null;
	rows: ComparisonRow[];
};

export type Check = {
	id: string;
	title: string;
	severity: 'HARD' | 'ADVISORY';
	outcome: 'PASS' | 'FAIL' | 'NOT_APPLICABLE';
	detail: string;
};

export type Financial = { status: string; label: string; reason: string; months_covered?: number };

export type Assumption = {
	key: string;
	kind: 'DRIVER' | 'POLICY' | 'NOTE';
	label: string;
	driver_ref: string | null;
	entity_id: string | null;
	value: string | null;
	unit: string | null;
	owner_role: string | null;
	source: string | null;
	rationale: string | null;
	impact_status: string;
};

export type TargetPackage = {
	package_id: string;
	project_id: string;
	process_id: string;
	fiscal_year: number;
	currency: string;
	revision: number;
	revision_id: string;
	latest_revision: number;
	content_hash: string;
	status: TargetStatus;
	status_label: string;
	created_by_name: string;
	created_at: string;
	baseline: {
		id: string;
		hash: string;
		use_class: string;
		cutoff: string;
		covered_label: string | null;
		missing_outlook_periods: string[];
		label: string;
	};
	calendar: {
		label: string;
		bridge_periods: string[];
		reported_target_periods: string[];
		actuals_cutoff: string;
	};
	scope: {
		entity_ids: string[];
		bu_ids: string[];
		units: { bu_id: string; name: string; entity_id: string }[];
	};
	targets: Target[];
	derived: { ebitda_margin_pct: number | null; ebitda_margin_label: string };
	assumptions: Assumption[];
	scenario_refs: { run_id: string; window_label: string; coverage: string; status: string }[];
	optimization_refs: { candidate_id: string; label: string; verdict: string | null }[];
	conditions: string[];
	is_official_target: boolean;
	is_approved_budget: false;
	calculation: {
		run_id: string;
		run_no: number;
		at: string;
		checks: Check[];
		summary: {
			hard_total: number;
			hard_passed: number;
			hard_failures: string[];
			advisories: string[];
		};
		financial: Financial | null;
		source_current: boolean;
		result_hash: string;
	} | null;
	comparisons?: Comparison[];
	actions?: Record<'edit' | 'calculate' | 'rebase' | 'submit', Action>;
};

export type ProjectTargets = {
	project_id: string;
	applies: boolean;
	fiscal_year?: number;
	baseline?: { accepted: boolean; reason: string | null };
	package?: TargetPackage | null;
	package_hidden?: string;
	can_create?: boolean;
};

export type Brief = {
	revision: number;
	content_hash: string;
	decision_question: string;
	summary: string;
	headline: {
		metric_id: string;
		label: string;
		value: string | null;
		basis: ComparisonRow | null;
	}[];
	findings: { id: string; title: string; detail: string }[];
	hard_blockers: { id: string; title: string; detail: string }[];
	conditions: string[];
	allowed_options: { key: string; title: string }[];
	recommendation_note: string;
	next_if_approved: string;
};

export type ApprovalView = {
	applies: boolean;
	item_id?: string;
	expected_candidate_hash?: string | null;
	acknowledgements?: { key: string; label: string }[];
	note?: string;
	brief?: Brief;
	package?: TargetPackage;
	can_decide?: boolean;
	why_not?: string | null;
	work_item_version?: number;
};
