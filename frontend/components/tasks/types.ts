/* What /api/agent-tasks returns (auto_ontology/server/ecl_dashboard/agent_tasks.py). */

import type { AgentLook } from '@/components/personal/agents';

export type Status = 'backlog' | 'todo' | 'in_progress' | 'in_review' | 'done' | 'canceled';
export type RunState = 'idle' | 'queued' | 'running' | 'stopping' | 'failed';
export type ToolKey = 'sql' | 'web' | 'plugins' | 'email' | 'reports' | 'canvas';

export const STATUSES: Status[] = ['backlog', 'todo', 'in_progress', 'in_review', 'done', 'canceled'];
export const STATUS_LABEL: Record<Status, string> = {
	backlog: 'Backlog',
	todo: 'Todo',
	in_progress: 'In progress',
	in_review: 'In review',
	done: 'Done',
	canceled: 'Canceled',
};
export const PRIORITY_LABEL: Record<number, string> = { 0: 'No priority', 1: 'Urgent', 2: 'High', 3: 'Medium', 4: 'Low' };

export type Task = {
	id: number;
	key: string;
	title: string;
	description: string;
	status: Status;
	priority: number;
	priority_label: string;
	labels: string[];
	assignee: string;
	created_by: string;
	run_state: RunState;
	run_error: string;
	run_no: number;
	change_request: string;
	tools: Record<ToolKey, boolean> | null;
	started_at: string | null;
	finished_at: string | null;
	created_at: string;
	updated_at: string;
};

export type Person = { id: string; name: string; email: string };
export type Agent = { name: string; look: AgentLook | null };

export type Expected = { seconds: number; runs: number } | null;

export type TaskList = {
	tasks: Task[];
	counts: Record<Status, number>;
	agent: Agent;
	tools: Record<ToolKey, boolean>;
	tool_labels: Record<ToolKey, string>;
	/** median duration of the runs that reached review, and how many runs it rests on */
	expected?: Expected;
	people: Person[];
	me: string;
	is_admin: boolean;
};

export type TaskEvent = {
	id: number;
	run_no: number;
	kind: 'step' | 'status' | 'comment' | 'system' | 'error';
	actor: string;
	tool: string;
	thought: string;
	input: Record<string, unknown> | null;
	output: string;
	ok: boolean;
	ms: number;
	created_at: string;
};

export type SynthSection = { heading: string; answers: number[]; paragraphs: string[]; takeaway: string };
export type Report = {
	title: string;
	headline: string;
	bullets: string[];
	sections: SynthSection[];
	recommendations: { action: string; owner: string; why: string }[];
	open_questions: string[];
	grounding: { grounded: boolean; ungrounded_numbers: string[]; attempts: number };
	model: string;
};
export type SavedQuery = { question: string; text: string; rows: Record<string, unknown>[]; columns: string[]; sql: string };

export type Deliverable =
	| { id: number; run_no: number; kind: 'report'; title: string; current: boolean; created_at: string; payload: { synthesis: Record<string, Report>; answers: SavedQuery[]; lang: 'en' | 'ar'; files: boolean; summary: string } }
	| { id: number; run_no: number; kind: 'answer'; title: string; current: boolean; created_at: string; payload: { text: string; grounded: boolean; ungrounded_numbers: string[] } }
	| { id: number; run_no: number; kind: 'dashboard_report'; title: string; current: boolean; created_at: string; payload: { headline: string | null; as_of: string | null } }
	| { id: number; run_no: number; kind: 'page'; title: string; current: boolean; created_at: string; payload: { page_id: number } };

export type Draft = { id: number; run_no: number; to_addrs: string; cc: string; subject: string; body: string; current: boolean; created_at: string };

export type TaskDetail = {
	task: Task;
	events: TaskEvent[];
	deliverables: Deliverable[];
	drafts: Draft[];
	agent: Agent;
	tools: Record<ToolKey, boolean>;
	tool_labels: Record<ToolKey, string>;
	/** median duration of the runs that reached review, and how many runs it rests on */
	expected?: Expected;
};

export type NewTask = { title: string; description: string; priority: number; labels: string[]; assignee: string; start: boolean; status?: Status };
