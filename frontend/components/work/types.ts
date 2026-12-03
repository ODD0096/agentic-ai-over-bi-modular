/* The Work read model as the API returns it (auto_ontology/server/work). Loose where the API adds fields per kind. */

export type State =
	| 'DRAFT'
	| 'READY'
	| 'IN_PROGRESS'
	| 'WAITING_INPUT'
	| 'BLOCKED'
	| 'IN_REVIEW'
	| 'AWAITING_APPROVAL'
	| 'COMPLETED'
	| 'CANCELED';

export type Person = { id: string; name: string; email?: string };

export type WorkItem = {
	id: string;
	tenant_id: string;
	type: string;
	title: string;
	description: string;
	module_id: string | null;
	project_id: string | null;
	process_id: string | null;
	step_instance_id: string | null;
	state: State;
	state_label: string;
	column: string;
	priority: number;
	priority_label: string;
	human_owner_id: string | null;
	assignee_role: string | null;
	created_by: string;
	due_at: string | null;
	readiness: string;
	labels: string[];
	blocked_reason: string | null;
	impact: Record<string, unknown>;
	source_system: string;
	version: number;
	created_at: string | null;
	updated_at: string | null;
	score: number;
	rank_reasons: string[];
	owner: Person | null;
	allowed_actions: string[];
	mine: boolean;
	legacy?: { system: string; status: string; open: string; note: string };
	agent?: { run_state: string | null; error: string | null };
	/** an approval or decision step's facts, the same on every screen (work/approvals.py) */
	approval?: ApprovalFacts;
	completed_at?: string | null;
};

/** One approval as one object: who asked, the amount against the authority limit, and the routes the step offers.
 *  Read from the process setup and the template's authority check (work/approvals.py); nothing typed for the page. */
export type ApprovalFacts = {
	requester: { id: string; name: string | null } | null;
	request_id: string | null;
	request_type: string | null;
	from_line: string | null;
	to_line: string | null;
	process_id: string | null;
	process_title: string | null;
	routes: { key: string; title: string }[];
	amount: number | null;
	unit: string | null;
	amount_label: string | null;
	limit: number | null;
	limit_holder: string | null;
	above_limit: boolean | null;
	decides_above: string | null;
	basis: string | null;
};

export type Column = { id: string; label: string; states: State[] };

export type ItemList = {
	items: WorkItem[];
	total: number;
	next: number | null;
	counts: Record<string, number>;
	columns: Column[];
	me: { id: string; permissions: string[]; roles: string[] };
	people: Person[];
};

export type Gate = {
	name: string;
	label: string;
	ok: boolean;
	code: string;
	detail: string;
	unavailable?: boolean;
	policy?: string | null;
	receipt_id?: string;
};

export type Route = { key: string; title: string; next: string; next_title: string };

export type StepView = {
	step_id: string;
	key: string;
	type: string;
	title: string | null;
	iteration: number;
	status: string;
	form: Record<string, unknown> | null;
	routes: Route[];
	gates: Gate[];
	exclude: string[];
	role: string | null;
	process: {
		id: string;
		title: string;
		status: string;
		template: string;
		template_version_id: string;
	};
};

export type Option = {
	id: string;
	option_key: string;
	title: string;
	recommendation: string;
	pros: string[];
	cons: string[];
	impact: string;
	required_checks: string[];
	route_key: string | null;
	next_step: string | null;
	rank: number;
	claim_ids: string[];
	evidence_refs: string[];
	origin: 'agent' | 'template' | 'alternative';
	status: string;
	status_reason: string | null;
};

export type Claim = {
	id: string;
	statement: string;
	kind: string;
	verification_state: string;
	detail: string;
};

export type Package = {
	id: string;
	status: string;
	summary: string;
	recommendation: string | null;
	unknowns: string[];
	source_hash: string;
	created_at: string;
	model: string | null;
};

export type AgentRun = {
	id: string;
	run_state: string;
	trigger: string;
	mode: string;
	requested_by: string;
	error: string | null;
	steps: { tool: string; found?: number; verified?: number; unsupported?: number }[];
	created_at: string;
	ended_at: string | null;
	model: string | null;
	tool_policy_version: string;
};

export type PackageView = {
	package: Package | null;
	options: Option[];
	claims: Claim[];
	runs: AgentRun[];
	fresh: { fresh: boolean; stale: string[]; unavailable: string[]; checked: number } | null;
	step: StepView | null;
	legacy?: boolean;
};

export type EvidenceRef = {
	id: string;
	subject_type: string;
	source_type: string;
	source_system: string;
	source_id: string;
	source_version: string | null;
	locator: string;
	statement: string | null;
	business_scope: Record<string, unknown>;
	method: { kind?: string; detail?: string; link?: string };
	as_of: string | null;
	verification_state: string;
	current_state: string;
	current_detail: string;
	authority: string;
	checked_at: string | null;
};

export type ClaimWithLinks = Claim & {
	links: {
		evidence_ref_id: string;
		relation: string;
		location: string;
		verification_state: string;
	}[];
};

export type Receipt = {
	id: string;
	validator_type: string;
	status: string;
	reason_code: string;
	detail: string;
	checked_at: string;
	rule_version: string;
};

export type EvidenceLedger = {
	package: Package | null;
	claims: ClaimWithLinks[];
	references: EvidenceRef[];
	receipts: Receipt[];
	legacy?: boolean;
};

export type DocLink = {
	link_id: number;
	relation: string;
	group: string;
	relevance: string;
	note: string;
	linked_by: string;
	linked_at: string;
	linked_version: string | null;
	document_id: string;
	state: 'current' | 'outdated' | 'withdrawn' | 'restricted' | 'unavailable';
	title: string | null;
	filename?: string;
	current_version?: string;
	effective_date?: string | null;
	source?: string;
	classification?: string;
	updated_at?: string | null;
	evidence?: 'verified' | 'relevant_unverified';
};

export type DocHit = {
	chunk_id: string;
	document_id: string;
	title: string;
	version: string;
	anchor: string;
	excerpt: string;
	source: string;
	effective_date: string | null;
	content_hash: string;
	injection_suspect: boolean;
};

export type AuditEvent = {
	id: number | string;
	actor_name?: string;
	/** the person's Work role(s), when the actor is a person of the organisation */
	actor_role?: string | null;
	/** the work item's title, when the event belongs to one */
	item_title?: string | null;
	on_behalf_of_name?: string | null;
	event_type: string;
	actor_type: 'human' | 'agent' | 'system';
	actor_id: string;
	on_behalf_of?: string | null;
	before_state?: string | null;
	after_state?: string | null;
	reason?: string | null;
	payload: Record<string, unknown>;
	occurred_at: string;
	template_version_id?: string | null;
	policy_version?: string | null;
	correlation_id?: string;
	hash?: string;
	decision_id?: string | null;
	/** a registered agent's model run (ai_agent_run): its model and tokens */
	table?: string;
	model?: string | null;
	tokens?: number;
	formal: boolean;
	legacy: boolean;
};

export type Context = {
	subject: WorkItem;
	organisation?: string;
	module?: string | null;
	business_scope?: Record<string, unknown>;
	process: {
		id: string;
		title: string;
		status: string;
		template: string;
		/** the template's code (WS4 shows its variance worklist) */
		code?: string | null;
		version: number;
		hash: string;
		started_by: Person;
		started_at: string;
	} | null;
	step?: StepView | null;
	why_me: string;
	next: { route: string | null; title: string; then: string }[];
	people: {
		actor_type: string;
		actor_id: string;
		name: string;
		responsibility: string;
		assigned_by: string;
		assigned_at: string;
		revoked_at: string | null;
		delegation_reason: string | null;
	}[];
	prior_decisions: {
		id: string;
		route_key: string;
		actor: string;
		rationale: string;
		decided_at: string;
		work_item_id: string;
	}[];
	evidence_summary: {
		package: string | null;
		package_status: string | null;
		claims: Record<string, number>;
		sources: number;
		documents: number;
		documents_restricted: number;
		documents_outdated: number;
	} | null;
	documents: DocLink[];
	freshness: PackageView['fresh'];
	permissions?: string[];
	snapshot?: { hash: string; changed: boolean };
	legacy?: WorkItem['legacy'];
};

export type ChatMessage = {
	id: number;
	role: 'user' | 'assistant';
	body: string;
	citations: {
		marker: string;
		evidence_id: string;
		source_type: string;
		locator: string;
		version: string | null;
	}[];
	ungrounded: string[];
	created_at: string;
};

export type QueueEntry = Pick<
	WorkItem,
	| 'id'
	| 'title'
	| 'type'
	| 'state'
	| 'state_label'
	| 'column'
	| 'readiness'
	| 'due_at'
	| 'priority'
	| 'priority_label'
	| 'score'
	| 'rank_reasons'
	| 'module_id'
	| 'process_id'
	| 'source_system'
	| 'legacy'
	| 'owner'
>;

export type Startable = {
	id: string;
	code: string;
	name: string;
	module_id: string;
	version: number;
	version_id: string;
	description: string;
	setup_form: Record<string, unknown> | null;
	startable_by: string[];
	can_start: boolean;
};

export type ProcessSummary = {
	id: string;
	title: string;
	status: string;
	template_title: string;
	module_id: string;
	version: number;
	started_by: string;
	started_at: string;
	project_id: string | null;
	current_step: { step_key: string; step_type: string; status: string } | null;
	blocked_items: number;
	stages: Stage[];
	people: number;
	open_items: number;
	health: 'active' | 'blocked' | 'completed';
};

export type GateReview =
	| 'pending'
	| 'running'
	| 'passed'
	| 'advisory'
	| 'blocked'
	| 'unavailable'
	| 'stale'
	| 'accepted'
	| null;

export type Stage = {
	key: string;
	title: string;
	who: string;
	state: 'done' | 'current' | 'blocked' | 'todo';
	reason: string | null;
	/** a gate in this stage and its final agent review (FP&A spec G4: a small mark, no big panel) */
	gate?: { id: string; name?: string; review: GateReview } | null;
	/** the engine steps grouped in this business stage */
	steps?: Stage[];
	due_at?: string | null;
	/** an automatic check: where it sends the work when it passes and when it does not */
	note?: string | null;
};

export type Insight = {
	item_id: string;
	title: string;
	module_id: string | null;
	state: string;
	rank_reasons: string[];
	package: {
		id: string;
		status: string;
		summary: string;
		recommendation: string | null;
		unknowns: string[];
		created_at: string;
	};
	claims: { id: string; statement: string; verification_state: string; evidence: string[] }[];
	options: {
		id: string;
		title: string;
		route_key: string | null;
		origin: string;
		status: string;
		next_step: string | null;
	}[];
	decided_by: string | null;
	/** the item's version (a decision names the version it was taken on) */
	version?: number;
	due_at?: string | null;
	approval?: ApprovalFacts | null;
};

export type Watch = {
	statement: string;
	dashboard: string;
	period: string;
	as_of: string;
	version: string;
	link?: string;
};

export type Notification = {
	id: number;
	kind: string;
	body: string;
	work_item_id: string | null;
	read_at: string | null;
	created_at: string;
};

export type HomeOverview = {
	/** Budgeting & FP&A blocks, when the organisation uses the module */
	fpa?: import('@components/fpa/HomeBlocks').FpaHome | null;
	insights: Insight[];
	by_module: Record<string, number>;
	organisation: string;
	me: {
		id: string;
		roles: string[];
		role_labels: string[];
		can_decide: boolean;
		is_admin: boolean;
	};
	priorities: WorkItem[];
	decisions: WorkItem[];
	counts: {
		open: number;
		decisions: number;
		prepared: number;
		overdue: number;
		blocked: number;
		columns: Record<string, number>;
	};
	agent_runs: {
		id: string;
		run_state: string;
		trigger: string;
		created_at: string;
		ended_at: string | null;
		error: string | null;
		item_id: string;
		title: string;
		/** the item's own state */
		item_state?: string;
		/** queued or running on an item that is still open */
		active?: boolean;
		/** the run state as shown: ITEM_CLOSED when a run never finished but its item was closed meanwhile */
		state_shown?: string;
	}[];
	legacy_agent_tasks: { id: string; title: string; run_state: string; open: string }[];
	processes: ProcessSummary[];
	projects: Project[];
	watchlist: Watch[];
	/** the Prioritization column's widget ids, in order (the organisation's list, or the default) */
	prioritization_widgets?: string[];
	/** the column's approved-forecast widgets (`forecast:<prediction>`) by id: figures from the approved rows only */
	prioritization_forecasts?: Record<string, ForecastCard>;
	/** stored, grounded AI analyses of the person's dashboard tiles (Home never asks a model) */
	ai_cards?: AiCard[];
	/** the code-written largest movements of the headline figures, only while no analysis is stored */
	movement_cards?: MovementCard[];
	notifications: Notification[];
	startable: Startable[];
};

export type AiCard = {
	id: string;
	dashboard_id: string;
	dashboard_title: string;
	tile_id: string;
	tile_title: string;
	title: string;
	tag: string;
	/** the most severe grounded finding's title (the analysis headline when there is no finding) */
	headline: string;
	/** that finding's text */
	body: string;
	/** the analysis headline */
	summary: string;
	severity: 'high' | 'medium' | 'low';
	/** the rows the analysis reads, as dashboard:tile and metric:id */
	evidence: string[];
	analysis_id: number | null;
	as_of: string | null;
	generated_at: string | null;
	data_changed: boolean;
	period: string;
	href: string;
};

export type MovementCard = {
	/** the dashboard id */
	tile: string;
	tile_name: string;
	headline: string;
	severity: string;
	href: string;
	derived: string;
	generated_at: string | null;
};

export type Project = {
	id: string;
	name: string;
	description: string;
	owner_id: string;
	owner: Person;
	module_refs: string[];
	status: string;
	planned_end_at: string | null;
	created_at: string;
	stats: { open: number; blocked: number; done: number };
	processes: number;
	stages: Stage[];
	lead_process: { id: string; title: string; template: string } | null;
	people: number;
	/** the project's people by name, owner first */
	members?: { id: string; name: string }[];
	updated_at?: string;
	health: 'active' | 'blocked' | 'completed';
};

export type ProcessGraphNode = {
	key: string;
	type: string;
	title: string;
	targets: string[];
	role: string | null;
	role_label: string | null;
	status: string;
	iteration: number;
};

export type ProcessView = {
	process: {
		id: string;
		title: string;
		status: string;
		started_by: string;
		started_at: string;
		completed_at: string | null;
		setup: Record<string, unknown>;
		template_version_id: string;
		project_id: string | null;
	};
	template: {
		id: string;
		version: number;
		version_id: string;
		hash: string;
		title: string;
		module_id: string;
	};
	project: { id: string; name: string } | null;
	graph: ProcessGraphNode[];
	steps: {
		id: string;
		step_key: string;
		step_type: string;
		iteration: number;
		status: string;
		started_at: string;
		completed_at: string | null;
		route_taken: string | null;
		outputs: Record<string, unknown>;
	}[];
	items: WorkItem[];
	decisions: {
		id: string;
		work_item_id: string;
		option_key: string;
		route_key: string;
		actor_id: string;
		actor_name?: string;
		actor_role?: string | null;
		rationale: string;
		decided_at: string;
	}[];
	started_by: Person;
	evidence?: EvidenceRef[];
	history?: AuditEvent[];
};

/** One point of an approved forecast: the expected value and its 80% band. */
export type ForecastPoint = {
	date: string;
	value: number | null;
	lo80: number | null;
	hi80: number | null;
};

/** An approved forecast as a Prioritization widget (`work/widgets.py` forecast_cards, `predict/approved.py`). */
export type ForecastCard = {
	spec_id: number;
	name: string;
	unit: string | null;
	run_id: number;
	version: string;
	as_of: string;
	approved_by: string | null;
	next: ForecastPoint;
	last: ForecastPoint;
	months: number;
	source: string;
	/** the same forecast in the widget registry (FCST-…), for its full chart */
	widget_id: string | null;
};

/** One in-app notification of the person (GET /work/notifications): what happened and where it opens. */
export type WorkNotification = {
	id: number;
	kind: string;
	body: string;
	href: string | null;
	work_item_id: string | null;
	read_at: string | null;
	created_at: string;
};
