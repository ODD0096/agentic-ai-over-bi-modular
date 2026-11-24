// The Financial Baseline API shapes (auto_ontology/server/baseline): only the fields the screens read.

export type Comparison = {
	reference: number | null;
	delta: number | null;
	pct: number | null;
	pct_status: string | null;
	favourable: boolean | null;
} | null;

export type Kpi = {
	kpi: string;
	label: string;
	unit: 'currency' | 'percent';
	direction: string;
	formula: string;
	metric_ref: string | null;
	metric_version: number | null;
	value_class: string;
	value_status: string;
	window_label: string;
	value: number | null;
	prior_ytd: number | null;
	budget_ytd: number | null;
	vs_prior: Comparison;
	vs_budget: Comparison;
	prior_fy: number | null;
	full_year: { status: string; missing_periods: string[]; reason: string };
};

export type Position = {
	kpi: string;
	label: string;
	value: number | null;
	prior: number | null;
	value_class: string;
	window_label: string;
	formula: string;
};

export type Control = {
	id: string;
	title: string;
	severity: 'HARD' | 'CONDITIONAL' | 'ADVISORY';
	outcome: 'PASS' | 'FAILED' | 'WARN' | 'NOT_AVAILABLE' | 'NOT_APPLICABLE';
	detail: string;
	affected: string[];
};

export type Finding = {
	id: string;
	finding_type: string;
	classification: string;
	severity: string;
	title: string;
	statement: string;
	impact: number | null;
	affected: string[];
	hypotheses: string[];
	needed_evidence: string[];
	suggested_owner_role: string;
	suggested_next_action: string;
	method?: string;
	linked_variance_cases?: string[];
};

export type Decision = {
	id: string;
	kind: string;
	reason: string;
	actor_name: string;
	actor_role: string | null;
	decision_owner_name: string | null;
	created_at: string;
	work_item_id: string | null;
};

export type Action = { allowed: boolean; reason: string | null };

export type Baseline = {
	baseline_id: string;
	project_id: string;
	cutoff: string;
	cutoff_label: string;
	fiscal_year: number;
	target_fiscal_year: number | null;
	scope: {
		entity_ids: string[];
		entities: { entity_id: string; name: string }[];
		scope_kind: string;
	};
	scope_kind: string;
	currency: string;
	display_scale: string | null;
	periods: Record<string, unknown> & {
		current_ytd: string[];
		prior_ytd: string[];
		missing_outlook: string[];
	};
	outlook: {
		status: string;
		missing_periods: string[];
		label: string;
		forecast_readiness: string;
	};
	allowed_use_class: string;
	provenance: {
		tier: string;
		label: string;
		warehouse_label: string;
		note: string | null;
		pipeline: { status: string; detail?: string; run_id?: string };
	};
	status: string;
	status_label: string;
	content_hash: string;
	source_hash: string;
	created_by_name: string;
	created_at: string;
	limitations: string[];
	comparison_versions: {
		approved_budget: {
			plan_id: string;
			name: string;
			frozen_hash: string;
			intact: boolean;
		} | null;
	};
	control_summary: {
		hard_passed: number;
		hard_total: number;
		failed: string[];
		next_issue: { id: string; title: string; detail: string } | null;
	};
	control_runs: {
		id: string;
		run_no: number;
		trigger: string;
		verdict: string;
		source_current: boolean;
		created_at: string;
	}[];
	decisions: Decision[];
	staleness: { stale: boolean; label: string; reason: string | null };
	results: {
		kpis: Kpi[];
		positions: Position[];
		unavailable: { kpi: string; label: string; status: string; reason: string }[];
		trend: {
			periods: string[];
			revenue: Record<string, (number | null)[]>;
			ebitda: Record<string, (number | null)[]>;
		};
		bridge: {
			status: string;
			reason?: string;
			steps?: { step: string; value: number; kind: string }[];
			residual?: number;
		};
		prior_bridge: { status: string; steps?: { step: string; value: number; kind: string }[] };
		by_bu: {
			bu_id: string;
			bu_name: string;
			entity_name: string;
			ebitda: number | null;
			ebitda_budget: number | null;
			ebitda_prior: number | null;
		}[];
		price_volume: {
			vs_prior_ytd: {
				entity_name: string;
				status: string;
				reason?: string;
				revenue_change?: number;
				volume_effect?: number;
				price_effect?: number;
				residual?: number;
				volume_unit?: string;
			}[];
			vs_budget: { status: string; reason: string };
		};
	};
	controls: Control[];
	diagnostics: { findings: Finding[]; method: string; brief: Record<string, unknown> };
	actions: Record<string, Action | boolean>;
};

export type BaselineListItem = {
	baseline_id: string;
	cutoff_label: string;
	status: string;
	status_label: string;
	allowed_use_class: string;
	created_at: string;
	created_by_name: string;
	staleness: { stale: boolean; label: string };
	control_summary: { hard_passed: number; hard_total: number };
};

export type Lineage = { step: string; label: string; detail: string | null; ref: string | null }[];
