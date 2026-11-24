/* The widget contract as the browser reads it (auto_ontology/server/widgets/schemas.py; docs/widgets/
   WIDGET_REGISTRY_CONTRACT.md). The browser computes no figure: every value is a row of a server result. */

export type DataStatus =
	| 'READY'
	| 'QUALIFIED'
	| 'NOT_READY'
	| 'STALE'
	| 'ERROR'
	| 'ACCESS_DENIED'
	| 'EMPTY';

export type ValueClass =
	| 'ACTUAL'
	| 'APPROVED_BUDGET'
	| 'APPROVED_TARGET'
	| 'OFFICIAL_FORECAST'
	| 'DRAFT'
	| 'SIMULATION'
	| 'CALCULATED'
	| 'AI_EXPLANATION';

export type FilterField = {
	/** prediction: one of the organisation's approved forecasts, its choices from scope-options */
	type: 'enum' | 'scope_entity' | 'scope_unit' | 'period' | 'int' | 'prediction';
	label: string;
	values?: string[] | null;
	default?: string | number | null;
	required?: boolean;
};

export type WidgetSummary = {
	logical_id: string;
	revision: number;
	content_hash: string;
	lifecycle: string;
	display_name: string;
	description: string;
	business_question: string;
	category: string;
	visualization: string;
	provider: { kind: string; ref: string };
	owner: string;
	value_classes: ValueClass[];
	filter_schema: Record<string, FilterField>;
	inspector: { id: string; tabs: string[] };
	allowed_placements: string[];
	ai_label_policy: string;
	release?: string | null;
	tags: string[];
	origin: string;
	retired: boolean;
};

export type Library = {
	definitions: WidgetSummary[];
	total: number;
	page: number;
	page_size: number;
	categories: Record<string, number>;
};

export type EvidenceRef = {
	kind: string;
	ref: string;
	label?: string;
	text?: string | null;
	note?: string;
	registry_value?: number | null;
	difference?: number;
};

export type WidgetResult = {
	tenant_id: string;
	instance_id: string | null;
	logical_id: string;
	resolved_definition_revision: number;
	definition_hash: string;
	resolved_scope: Record<string, unknown>;
	config: Record<string, string | number | string[]>;
	as_of: string | null;
	actuals_cutoff: string | null;
	currency: string | null;
	amount_scale: string;
	time_basis: string;
	data_product_versions: Record<string, unknown>;
	metric_versions: Record<string, number>;
	forecast_run_ref: string | null;
	plan_artifact_ref: string | null;
	engine_version: string | null;
	result_hash: string;
	evidence_refs: EvidenceRef[];
	control_status: { state: string; findings: Record<string, unknown>[] };
	data_status: DataStatus;
	value_class: ValueClass | null;
	series: { name: string; value_class: ValueClass | null }[];
	rows: Record<string, string | number | boolean | null>[];
	render: Record<string, unknown>;
	title: string;
	subtitle: string | null;
	reason: string | null;
	limitations: string[];
	provenance_tier: string | null;
	refreshed_at: string;
	served_from_cache: boolean;
	lifecycle: string | null;
};

export type WidgetInstance = {
	instance_id: string;
	logical_id: string;
	revision: number;
	source_policy: 'latest_authorized' | 'pin_versions';
	visibility: 'private' | 'shared' | 'organization';
	title: string | null;
	saved_config: Record<string, string | number | string[]>;
	status: string;
	version: number;
	mine: boolean;
	resolved_revision: number;
	lifecycle: string;
	display_name?: string;
	notes: string[];
};

export type ScopeOptions = {
	entities: { value: string; label: string }[];
	units: { value: string; label: string }[];
	/** the organisation's approved forecasts (the forecast widget's prediction choice) */
	predictions?: { value: string; label: string }[];
};

export type AdminDefinition = WidgetSummary & {
	published_revision: number | null;
	latest_revision: number;
	latest_status: string;
	latest_hash: string;
	latest_author: string;
	latest_origin: string;
	validation: { status: string; created_at: string; validation_id: string } | null;
	/** why its preview cannot be drawn for this administrator (a module or permission it needs), or null */
	preview_blocked?: string | null;
	usage: {
		instances: number;
		pinned_instances: number;
		by_visibility: Record<string, number>;
		placements: Record<string, number>;
		legacy_aliases: number;
	};
	revisions: {
		revision: number;
		status: string;
		origin: string;
		created_by: string;
		content_hash: string;
		published_by: string | null;
		publish_reason: string | null;
		created_at: string | null;
	}[];
};

export type AdminRegistry = {
	definitions: AdminDefinition[];
	reserved: {
		logical_id: string;
		display_name: string;
		first_process: string;
		reuse: string[];
		note: string;
	}[];
	policy: { four_eyes: boolean; publisher: string };
	me: { can_publish: boolean; can_edit: boolean };
};
