/* What the Automation Center API returns (auto_ontology/server/ecl_dashboard/automation.py). Every organisation
   gets the same shapes; its dashboards, periods, filters and headline figures come from /automations/catalog. */

export type Person = { id: string; name: string; email: string; role: string | null };
export type Option = { value: string; label: string };

export type Catalog = {
	organisation: string;
	as_of: string;
	periods: Option[];
	default_period: string;
	period_basis: 'flow' | 'snapshot';
	filters: { id: string; label: string; all_label: string; options: Option[] }[];
	dashboards: { id: string; title: string }[];
	/** The headline figures a trigger can watch: rows of each dashboard's KPI query, as they are now. */
	kpis: {
		dashboard_id: string;
		dashboard: string;
		label: string;
		format: string | null;
		unit: string | null;
		value: number;
		prev: number | null;
		rate: boolean;
		value_text: string;
		prev_text: string | null;
		change_text: string | null;
		sources: string[];
	}[];
	styles: Option[];
};

export type Filters = Record<string, string>;

export type Schedule = {
	id: number;
	name: string;
	owner_id: string;
	dashboards: string[];
	period: string;
	filters: Filters;
	style: string | null;
	recurrence: 'daily' | 'weekly' | 'monthly';
	days: number[];
	month_day: number;
	at_time: string;
	tz: string;
	recipients: string[];
	approvers: string[];
	requires_approval: boolean;
	enabled: boolean;
	pending_instruction: string;
	next_run_at: string | null;
	last_run_at: string | null;
	scope_text: string;
};

export type Condition = 'above' | 'below' | 'rise' | 'fall' | 'move';

export type Trigger = {
	id: number;
	name: string;
	owner_id: string;
	dashboard_id: string | null;
	kpi: string | null;
	kpi_format: string | null;
	condition: Condition;
	period: string;
	filters: Filters;
	threshold: number;
	frequency: 'hourly' | 'daily' | 'weekly';
	action: 'alert' | 'alert_report';
	recipients: string[];
	approvers: string[];
	requires_approval: boolean;
	enabled: boolean;
	armed: boolean;
	last_checked_at: string | null;
	last_value: number | null;
	last_text: string | null;
	last_asof: string | null;
	next_check_at: string | null;
	rule_text: string;
};

export type TaskStatus =
	| 'queued'
	| 'running'
	| 'awaiting_approval'
	| 'approved'
	| 'delivered'
	| 'rejected'
	| 'changes_requested'
	| 'failed';

/** An alert: the watched row as the dashboard returned it, and the sentence written from it. */
export type Alert = { text?: string; value: number; threshold: number; as_of: string };

export type Task = {
	id: number;
	kind: 'report' | 'alert';
	schedule_id: number | null;
	trigger_id: number | null;
	owner_id: string;
	title: string;
	status: TaskStatus;
	scope_text: string;
	instruction: string;
	version_id: number | null;
	version: { id: number; no: number; as_of: string; slides: number | null } | null;
	alert: Alert | null;
	error: string | null;
	recipients: string[];
	approvers: string[];
	requires_approval: boolean;
	due_at: string | null;
	started_at: string | null;
	finished_at: string | null;
	decided_by: string | null;
	decided_at: string | null;
	decision_note: string | null;
	created_at: string;
	can_decide: boolean;
};

export type Delivery = {
	task_id: number;
	version_id: number | null;
	delivered_at: string;
	read_at: string | null;
	title: string;
	kind: 'report' | 'alert';
	alert: Alert | null;
	scope_text: string;
	version_no: number | null;
	as_of: string | null;
};

export type AuditRow = {
	id: number;
	at: string;
	user_id: string;
	action: string;
	task_id: number | null;
	version_id: number | null;
	schedule_id: number | null;
	trigger_id: number | null;
	detail: string;
};

export type SystemJob = {
	id: string;
	name: string;
	what: string;
	cadence: string;
	last_run_at: string | null;
	last_status: string | null;
	next_run_at: string | null;
	source: string;
};

export type Overview = {
	me: { id: string; is_admin: boolean };
	organisation: string;
	people: Person[];
	schedules: Schedule[];
	triggers: Trigger[];
	tasks: Task[];
	deliveries: Delivery[];
	/** Jobs the platform runs on its own (Morning brief, AI refresh, daily data refresh, weekly decks), from each
	    worker's rows; read-only here. */
	system_jobs: SystemJob[];
	now: string;
	email_available: boolean;
};
