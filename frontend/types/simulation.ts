/* The Scenario Simulation contract as the browser reads it (auto_ontology/server/simulation; docs/scenario/
   SCENARIO_ENGINE_CONTRACT.md). The browser computes no figure: every value is a field of a server result. */

export type BaselineStatus = 'VALIDATED' | 'QUALIFIED' | 'BLOCKED';

export type Baseline = {
	id: string;
	fiscal_year: number;
	actuals_cutoff: string;
	source_plan_id: string;
	source_plan_status: string;
	basis: 'QUALIFIED_PLANNING_BRIDGE' | 'APPROVED_OUTLOOK';
	status: BaselineStatus;
	coverage: 'COMPLETE' | 'PARTIAL' | 'NONE';
	periods_calculated: string[];
	periods_reported: string[];
	periods_reported_covered: string[];
	missing_reported: string[];
	bridge_periods: string[];
	base_hash: string | null;
	limitations: string[];
	blockers: { code: string; message: string }[];
	checks: { control_id: string; status: string; max_abs_diff: number }[];
	label: string;
	actuals_label: string;
	reporting_currency: string;
	created_at: string;
	staleness?: { stale: boolean; reason: string | null };
};

export type Candidate = {
	plan_id: string;
	name: string;
	kind: string;
	status: string;
	fiscal_year: number | null;
	basis: string;
	label: string;
	driver_periods: { first: string | null; last: string | null; values: number };
};

export type Driver = {
	driver_ref: string;
	entity_id: string | null;
	entities: string[];
	business_name: string;
	physical_unit: string;
	unit_kind: 'percent' | 'absolute';
	section: string;
	metric_refs: string[];
	source_ref: string | null;
	range: { min: number | null; max: number | null };
	binding_status: 'BOUND' | 'UNBOUND';
	unbound_reason: string | null;
	editable: boolean;
	methods: string[];
	baseline_values: Record<string, number>;
};

export type Adjustment = {
	driver_ref: string;
	entity_id: string | null;
	period_from: string;
	period_to?: string;
	method: string;
	value: number;
	profile?: Record<string, unknown>;
	reason: string;
};

type Pair = { fy: number | null; covered: number | null };

export type KpiRow = {
	kpi: string;
	label: string;
	metric_ref: string | null;
	basis: string;
	unit: 'currency' | 'percent';
	status: 'AVAILABLE' | 'UNAVAILABLE';
	reason: string | null;
	window_label: string;
	baseline: Pair;
	scenario?: Pair;
	delta?: Pair;
};

export type Check = { control_id: string; status: string; max_abs_diff?: number };
export type Constraint = {
	status: string;
	worst_period?: string;
	worst_entity?: string;
	value?: number | null;
	limit?: number | null;
};

export type SimResult = {
	scope: 'group' | 'entities';
	group: { kpis: KpiRow[] } | null;
	entities: Record<string, { kpis: KpiRow[] }>;
	checks: Check[];
	constraints: Record<string, Constraint> | null;
	constraint_feasible: boolean | null;
	engine_valid: boolean;
	constraints_note?: string;
};

export type Preview = {
	status: string;
	value_class: 'SIMULATION';
	baseline_ref: string;
	result_hash: string;
	window_label: string;
	limitations: string[];
	result: SimResult;
	is_official_forecast: false;
};

export type ScenarioRow = {
	scenario_id: string;
	display_name: string;
	scenario_kind: string;
	revision: number;
	baseline_id: string;
	assumptions: (Omit<Adjustment, 'value' | 'profile'> & {
		value?: number;
		profile?: Record<string, unknown>;
		physical_unit?: unknown;
	})[];
	rationale: string;
	latest_run: { id: string; status: string; result_hash: string } | null;
	stale: { stale: boolean; reason: string | null };
	selection: { id: string; project_id: string } | null;
};

export type CompareColumn = {
	key: string;
	label: string;
	kind: string | null;
	scenario_id: string | null;
	revision: number | null;
	result_hash: string;
	engine_valid: boolean;
	constraint_feasible: boolean | null;
	breaches?: string[] | null;
	status?: string;
	kpis: KpiRow[];
};

export type Comparison = {
	columns: CompareColumn[];
	window_label: string;
	stale: { stale: boolean; reason: string | null };
	scope: string;
	entity_id: string | null;
	ranking_note: string;
};

export type RunOut = {
	run_id: string;
	mode: string;
	status: string;
	result_hash: string;
	summary: Record<string, unknown>;
	result: Record<string, unknown>;
	window_label: string;
};
