/* The shapes the FP&A API returns (auto_ontology/server/fpa). Figures are numbers in currency units; the screens
   scale them (EUR thousands, AED millions) and every tile carries the basis it was derived from. */

export type DashboardId = 'planning' | 'budget_control' | 'actuals_variance' | 'peer_benchmarking';

export type Tile = {
	id: string;
	label: string;
	value: number | string | null;
	unit: 'currency' | 'count' | 'fte' | 'text' | 'ratio' | 'pct' | 'days';
	basis: string;
	badge?: number;
	badge_label?: string;
	/** one short sub-line under the figure ("of €114.3M target · 3 of 5 units in") */
	sub?: string;
	/** Budget → Submitted proposal: the group target and how many units are in (audit P6) */
	of_target?: number;
	units_in?: number;
	units_total?: number;
};

export type Context = {
	organisation: string;
	synthetic: boolean;
	banner: string | null;
	company: Record<string, string | number | null>;
	currency: string;
	scale: 'thousands' | 'millions' | 'units' | null;
	cutoff: string | null;
	needs: string | null;
	entities: { id: string; name: string; segment?: string }[];
	business_units: { id: string; name: string; entity_id: string }[];
	forecast_version: { id: string; name: string; status: string } | null;
	scope: {
		all: boolean;
		entities: string[];
		business_units: string[];
		cost_centers: string[];
		roles: string[];
		permissions: string[];
	};
	roles: { id: string; label: string }[];
	dashboards: DashboardId[];
	settings_version: number;
};

export type OverviewTile = {
	dashboard_id: DashboardId;
	title: string;
	question: string | null;
	status: string | null;
	preview_metrics: {
		label: string;
		value: number | string | null;
		unit: Tile['unit'];
		basis: string;
	}[];
	preview_asof: string | null;
	primary_deep_link: string;
	tabs?: string[] | null;
	data_quality_label: string | null;
	spark?: (number | null)[] | null;
};

export type Overview = {
	dashboards: DashboardId[];
	tiles: OverviewTile[];
	routes: Record<DashboardId, string>;
	empty: string | null;
};

export type Lines = Record<string, Record<string, number | null>>;

export type StatementRow = {
	line: string;
	actual: Record<string, number | null>;
	forecast: Record<string, number | null>;
	total: number | null;
	kind: 'flow' | 'position';
};

export type Check = {
	control_id: string;
	status: 'PASS' | 'FAIL';
	max_abs_diff?: number;
	where?: string[];
};

export type Statements = {
	cutoff: string;
	actual_periods: string[];
	periods: string[];
	sections: Record<'pl' | 'bs' | 'cf' | 'workforce', StatementRow[]>;
	checks: Check[];
	input_hash: string;
	engine_version: string;
	warnings: string[];
};

export type Kpis = Record<string, number | null>;

export type Driver = {
	driver_id: string;
	entity_id: string;
	name: string;
	section: string;
	unit: string;
	owner_role: string | null;
	min_value: number | null;
	max_value: number | null;
	exposure: string | null;
	source: string | null;
	status: string;
	current: number | null;
	effective_from: string | null;
	periods: number;
	engine_linked?: boolean;
	last_change: {
		old_value: number | null;
		new_value: number;
		actor: string;
		reason: string;
		recorded_at: string;
	} | null;
};

export type Preview = {
	cutoff: string;
	periods: string[];
	baseline: { group: Lines; entities: Record<string, Lines> };
	adjusted: { group: Lines; entities: Record<string, Lines> };
	delta: { group: Lines; entities: Record<string, Lines> };
	kpis: Record<string, { baseline: number | null; adjusted: number | null }>;
	changed_drivers: {
		driver_id: string;
		entity_id: string;
		period: string;
		old: number | null;
		new: number | null;
	}[];
	dependency_path: {
		driver_id: string;
		affected_lines: string[];
		paths: Record<string, string[]>;
	}[];
	changed_lines: string[];
	checks: Check[];
	constraints: Record<
		string,
		{
			status: string;
			worst_period?: string | null;
			value?: number | null;
			limit?: number | null;
			basis?: string;
		}
	>;
	feasible: boolean;
	is_official: false;
	base_hash: string;
	result_hash: string;
	engine_version: string;
	warnings: string[];
};

export type GateMark =
	| 'pending'
	| 'running'
	| 'passed'
	| 'advisory'
	| 'blocked'
	| 'unavailable'
	| 'stale'
	| 'accepted'
	| null;

export type Review = {
	id: string;
	gate_id: string;
	gate_name: string;
	route_key: string;
	mode: string;
	status: string;
	attempts: number;
	created_at: string;
	candidate_hash: string;
	policy_version: string;
	prompt_version: string;
	candidate: { kind: string; ref: string; hash: string; totals: Record<string, unknown> };
	label?: string;
	review: {
		id: string;
		status: 'PASS' | 'ADVISORY' | 'BLOCKER' | 'UNAVAILABLE' | 'STALE';
		controls: {
			control_id: string;
			label: string;
			status: string;
			hard: boolean;
			detail: string;
			evidence_ref: string;
		}[];
		findings: {
			severity: string;
			checklist_item: number;
			claim: string;
			evidence_refs: string[];
			recommended_owner_role: string;
		}[];
		unsupported: { claim: string }[];
		next_gate_allowed: boolean;
		overridable: boolean;
		summary: string;
		model_trace: Record<string, unknown>;
		created_at: string;
	} | null;
	requested_by?: {
		id: string;
		action: string;
		reason: string;
		actor_id: string;
		actor_name?: string | null;
		created_at: string;
	} | null;
	resolutions: {
		id: string;
		action: string;
		reason: string;
		actor_id: string;
		actor_name?: string | null;
		created_at: string;
	}[];
};
