/* Budget submissions (Step 07) as the API returns them (/api/budget/v1). Money is a decimal string in currency units;
   null is missing (never zero). */

export type Money = string | null;

export interface Gap {
	metric_id: string;
	label: string;
	target: Money;
	bottom_up: Money;
	gap: Money;
	gap_pct: number | null;
	status: 'ON_TARGET' | 'BELOW' | 'ABOVE' | 'NO_SUBMISSION' | 'NO_TARGET' | 'NOT_COMPARABLE';
	favourable: boolean | null;
}

export interface Pl {
	revenue: Money;
	cogs: Money;
	personnel: Money;
	other_opex: Money;
	depreciation: Money;
	gross_profit: Money;
	ebitda: Money;
	ebit: Money;
	ebitda_margin_pct: number | null;
	ebitda_margin_status: string;
}

export interface Check {
	id: string;
	title: string;
	severity: 'HARD' | 'ADVISORY';
	outcome: 'PASS' | 'FAIL' | 'NOT_APPLICABLE';
	detail: string;
}

export interface Review {
	kind: string;
	reason: string;
	by_name: string;
	at: string;
}

export interface Unit {
	submission_id: string;
	bu_id: string;
	name: string;
	owner_name: string;
	status: string;
	status_label: string;
	revision: number;
	content_hash: string | null;
	targets: Record<string, Money> | null;
	pl: Pl | null;
	gaps: Gap[];
	hard_failures: string[];
	last_review: Review | null;
	exception: { id: string; reason_code: string; review_by: string } | null;
}

export interface Action {
	allowed: boolean;
	why: string | null;
}

export interface Exception {
	id: string;
	bu_id: string;
	name: string;
	reason_code: string;
	reason_label: string;
	detail: string;
	proposed_by_name: string;
	review_by: string;
	decision: 'APPROVED' | 'REJECTED' | null;
	decided_by_name: string | null;
	valid: boolean;
	waivable: boolean;
	can_decide: boolean;
}

export interface Run {
	id: string;
	run_no: number;
	status: string;
	candidate_hash: string;
	result_hash: string;
	submitted: boolean;
	checks: Check[];
	hard_failures: string[];
	output: {
		pl: Pl;
		monthly_pl: (Pl & { period: string; label: string })[];
		reconciliation: (Gap & { bu_id: string; name: string; treatment: string })[];
		comparison: Record<
			string,
			{
				submitted_scope_target: Money;
				submitted_scope_bottom_up: Money;
				submitted_scope_gap: Money;
				target_without_submission: Money;
			}
		>;
		three_statements: { status: string; reason: string };
		limitations: string[];
		tieouts: { group_total: Money; by_entity: Record<string, Money> };
	};
}

export interface Cycle {
	cycle_id: string;
	project_id: string;
	fiscal_year: number;
	currency: string;
	calendar: { budget_periods: string[]; bridge_periods: string[]; label: string };
	target_ref: { package_id: string; revision_no: number; content_hash: string };
	status: string;
	status_label: string;
	counts: Record<string, number>;
	units: Unit[];
	manifest: {
		current: {
			status: string;
			problems: string[];
			expected_bu_ids: string[];
			accepted: unknown[];
			waived: unknown[];
			unresolved_bu_ids: string[];
			candidate_hash: string;
		};
		frozen: { id: string; manifest_no: number; hash: string; current: boolean } | null;
	};
	exceptions: Exception[];
	run: Run | null;
	gates: Record<
		'G2' | 'G3',
		{ decided_by_name: string; candidate_hash: string; at: string } | null
	>;
	actions: Record<'review' | 'propose_exception' | 'prepare_g2' | 'calculate', Action>;
	value_class: string;
}

export interface GridRow {
	cost_center_id: string;
	cost_center: string;
	account_id: string;
	account: string;
	line: string | null;
	line_label: string;
	months: Money[];
	annual: Money;
	complete: boolean;
}

export interface Submission {
	submission_id: string;
	cycle_id: string;
	fiscal_year: number;
	currency: string;
	name: string;
	owner_name: string;
	periods: { period: string; label: string }[];
	bridge_periods: string[];
	cost_centers: { cost_center_id: string; name: string }[];
	accounts: {
		account_id: string;
		code: string;
		name: string;
		line: string;
		line_label: string;
		sign: string;
	}[];
	targets: Record<string, Money> | null;
	status: string;
	status_label: string;
	revision: number;
	latest_revision: number;
	content_hash: string | null;
	grid: GridRow[];
	pl: Pl;
	checks: Check[];
	summary: { ready: boolean; hard_failures: string[] };
	gaps: Gap[];
	last_review: Review | null;
	exception: { reason_code: string } | null;
	history: {
		revision: number;
		change_kind: string;
		reason: string;
		content_hash: string;
		by_name: string;
		at: string;
		reviews: Review[];
	}[];
	actions: Record<'edit' | 'submit' | 'review' | 'return', Action>;
}

export interface ProjectBudget {
	project_id: string;
	applies: boolean;
	fiscal_year?: number;
	target_gate?: { ok: boolean; message: string };
	cycle?: {
		cycle_id: string;
		status: string;
		status_label: string;
		counts: Record<string, number>;
		units: {
			bu_id: string;
			name: string;
			status: string;
			status_label: string;
			owner_name: string;
		}[];
	} | null;
	own_submissions?: { submission_id: string; bu_id: string }[];
	can_open?: boolean;
	why_not?: string | null;
}

export interface TaskInfo {
	applies: boolean;
	kind?: 'submission' | 'cycle' | 'approval';
	submission_id?: string;
	cycle_id?: string | null;
	project_id?: string;
	gate?: string;
}

export interface ApprovalView {
	applies: boolean;
	gate?: 'G2' | 'G3';
	title?: string;
	note?: string;
	cycle?: { cycle_id: string; fiscal_year: number; currency: string; status_label: string };
	candidate?: { ref: string; hash: string; version: number };
	expected_candidate_hash?: string;
	headline?: { label: string; value: string | number | null; format: 'money' | 'count' }[];
	controls?: { id: string; title: string; passed: boolean; detail: string }[];
	hard_blockers?: { id: string; title: string; detail: string }[];
	findings?: { id: string; detail: string }[];
	acknowledgements?: { key: string; label: string }[];
	allowed_options?: { key: string; title: string; rework: boolean }[];
	units?: { bu_id: string; name: string; status: string; status_label: string; gaps: Gap[] }[];
	work_item_version?: number;
	can_decide?: boolean;
	why_not?: string | null;
	next_if_approved?: string;
}
