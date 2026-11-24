// Admin → Data & AI Flow Explorer: the API's contract (auto_ontology/server/flow/). Every status comes from the
// server; the screen never invents or recolours one.

export type FlowView = 'module' | 'agent' | 'lineage';

export type EvidenceClass =
	| 'observed_execution'
	| 'observed_data_access'
	| 'declared_config'
	| 'derived_from_definition'
	| 'candidate_proposal'
	| 'not_verified';

export type FlowNode = {
	id: string;
	kind: string;
	label: string;
	subtitle: string;
	stage: string;
	processing_status: string;
	quality_status: string;
	certification_state: string;
	evidence_state: string;
	last_observed_at: string | null;
	reasons: string[];
	redacted: boolean;
	avatar: string | null;
	ref: string | null;
	available_tabs: string[];
};

export type FlowEdge = {
	id: string;
	from: string;
	to: string;
	relation: string;
	evidence_class: EvidenceClass;
	certainty: 'confirmed' | 'possible' | 'unknown';
	evidence_refs: Record<string, unknown>[];
	first_observed_at: string | null;
	last_observed_at: string | null;
	missing_evidence_reason: string | null;
	note: string;
};

export type FlowWarning = { code: string; message: string };

export type FlowGraph = {
	view: FlowView;
	scope: Record<string, unknown>;
	graph_version: string;
	as_of: string;
	data_as_of: string | null;
	policy_version: string;
	coverage: Record<string, unknown>;
	stages: { id: string; label: string; count: number }[];
	nodes: FlowNode[];
	edges: FlowEdge[];
	focus: string[];
	summary: {
		node_count: number;
		edge_count: number;
		observed_node_count: number;
		observed_edge_count: number;
		declared_edge_count: number;
		unverified_links: number;
		by_kind: Record<string, number>;
	};
	warnings: FlowWarning[];
	legend: Record<string, string>;
	pagination: { cursor: string | null; has_more: boolean };
	trace_completeness?: 'LINKED' | 'PARTIAL' | 'NOT_AVAILABLE';
	reach?: Record<string, { depth: number; certainty: string; direction: string }>;
};

export type FlowFacets = {
	organisation: string;
	modules: {
		id: string;
		label: string;
		domain: string;
		metrics: number;
		metrics_in_force: number;
		evidence: 'EVIDENCE' | 'NO_EVIDENCE_YET';
	}[];
	unmapped_module_folders: { id: string; label: string }[];
	agents: {
		id: string;
		name: string;
		module: string;
		figure: string;
		enabled: boolean;
		skills: string[];
	}[];
	lineage_subjects: { id: string; label: string; kind: string; subtitle: string }[];
	entities: string[];
	entities_reason: string;
	adapters: Record<string, unknown>;
	warnings: FlowWarning[];
	policy_version: string;
};

export type FlowLink = FlowEdge & {
	node: { id: string; label: string; kind: string; redacted: boolean };
};

export type FlowFact = { label: string; value: unknown; source: string };

export type FlowCheck = {
	id: string;
	label: string;
	result: 'PASS' | 'FAILED' | 'UNKNOWN';
	observed: unknown;
	run_id: string;
	observed_at: string | null;
	source: string;
};

export type FlowNodeDetail = {
	node: FlowNode & {
		resource_ref: Record<string, unknown>;
		owner: { display_name: string | null; unassigned_reason: string | null };
		facts: FlowFact[];
		checks: FlowCheck[];
		runs: Record<string, unknown>[];
		access: FlowFact[];
	};
	stage_label: string;
	tabs: {
		overview: { facts: FlowFact[]; reasons: string[] };
		quality: { status: string; checks: FlowCheck[]; note: string | null };
		lineage: { upstream: FlowLink[]; downstream: FlowLink[] };
		runs: { runs: Record<string, unknown>[]; note: string | null };
		usage: {
			observed: FlowLink[];
			declared: FlowLink[];
			derived: FlowLink[];
			unverified: FlowLink[];
		};
		access: { rights: FlowFact[]; visible_to: string; classification: string; note: string };
	};
};

export type FlowImpact = {
	node_id: string;
	direction: 'downstream' | 'upstream';
	affected: {
		id: string;
		label: string;
		kind: string;
		depth: number;
		certainty: string;
		via: string;
	}[];
	confirmed: number;
	possible: number;
	unknown: number;
	note: string;
};

export type FlowRun = {
	run_id: string;
	status: string;
	started_at: string;
	finished_at: string | null;
	agents: string[];
	person: string;
};

export type FlowEvent = {
	type: string;
	at: string | null;
	agent?: string;
	agent_id?: string;
	tool?: string;
	status?: string;
	observed_resources?:
		| { kind: string; database?: string; relation?: string; ref?: string }[]
		| null;
	query_fingerprint?: string | null;
	policy?: string;
	duration_ms?: number | null;
	source: string;
	ref: string;
};

export type FlowEvents = {
	run_id: string;
	events: FlowEvent[];
	trace_completeness: 'LINKED' | 'NOT_AVAILABLE';
	missing: string | null;
	replay: string;
};
