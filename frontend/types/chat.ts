// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

export type ChatMessage = {
	id: string;
	role: 'user' | 'assistant';
	content: string;
	sql?: string;
	sqlResponse?: string;
	thoughts?: string;
	timestamp: number;
	/** arrived in this session (shown word by word), not loaded from history */
	live?: boolean;
	/** answered by the Sidekick (ADR-21): its steps and what it waits on */
	sidekick?: SidekickInfo;
};

/** One tool call of the Sidekick, as a line with an icon (ADR-21 §3). */
export type ToolStepEvent = {
	type: 'tool_step';
	id: string;
	tool: string;
	icon: string;
	label: string;
	status: 'running' | 'done' | 'failed' | 'refused' | 'waiting';
	ms: number;
	detail: string;
	/** the team agent that made this call; absent for the Chief of Staff's own steps */
	agent?: string;
};

/** A sub-task the Chief of Staff gave a team agent. */
export type TeamSubtask = {
	index: number;
	title: string;
	status: 'pending' | 'working' | 'done';
	result?: string;
};

/** One functional agent at work for the Chief of Staff (its card in the AI workspace). */
export type TeamAgent = {
	id: string;
	name: string;
	figure: string;
	module: string;
	task: string;
	subtasks: TeamSubtask[];
	status: 'selected' | 'working' | 'done' | 'failed';
	summary: string;
	ms: number;
	tokens: number;
	tools: string[];
	steps: ToolStepEvent[];
	/** why an agent and not the lead's own tools (owner, 20 Nov 2026): its own method, work in parallel, a lot of data */
	why?: 'method' | 'parallel' | 'volume' | '';
	why_detail?: string;
};

export type AgentPlanEvent = {
	type: 'agent_plan';
	agents: Array<
		Pick<
			TeamAgent,
			'id' | 'name' | 'figure' | 'module' | 'task' | 'subtasks' | 'why' | 'why_detail'
		>
	>;
};
export type AgentEvent = {
	type: 'agent';
	id: string;
	status: TeamAgent['status'];
	task?: string;
	summary?: string;
	ms?: number;
	tokens?: number;
	tools?: string[];
};
export type SubtaskEvent = {
	type: 'subtask';
	agent: string;
	index: number;
	title: string;
	status: TeamSubtask['status'];
	result?: string;
};
export type TeamEvent = AgentPlanEvent | AgentEvent | SubtaskEvent | ToolStepEvent;

/** What a waiting Sidekick run asks of the person: a question, or a draft to keep or discard. */
export type SidekickPending =
	| {
			kind: 'question';
			question: string;
			choices: string[];
			/** H4: the question's id (an answer names it) and its shape: one choice, several, or a typed answer */
			question_id?: string;
			answer_type?: 'choice' | 'multi' | 'text';
	  }
	| { kind: 'approval'; proposal_id: string; proposal_kind: string; summary: string }
	/** the model did not answer in time: the run is kept, Try again continues it from its last step */
	| { kind: 'retry' };

export type SidekickInfo = {
	thread_id: string;
	pending: SidekickPending | null;
	tools_used: string[];
	steps: ToolStepEvent[];
	/** the team the Chief of Staff called for this answer, if any */
	team?: TeamAgent[];
	/** the stored answer's id (a live answer; a reloaded one is its message id) */
	message_id?: string | null;
	/** the answer judge's verdict on how the lead used its team's answers (LLM as a judge) */
	judge?: AnswerJudgement;
	/** the answer's figures checked in code against everything the run read (figure_check.py) */
	figure_check?: FigureCheck | null;
	/** how the question was answered (Harness V3.1 H3, mode.py): read directly, pointed to a Workspace, or investigated */
	mode?: SidekickMode | null;
};

export type SidekickMode = {
	mode: 'DIRECT' | 'AI_FUNCTION' | 'WORKFLOW' | 'AGENT';
	task_type: string;
	reason: string;
};

/** How many figures an answer has, and which of them were not found in what the run read. */
export type FigureCheck = {
	figures: number;
	not_found: string[];
	derived?: string[];
	read: number;
};

/** LLM as a judge of a Chief of Staff answer (POST /api/chat/sidekick/messages/{id}/judge). */
export type AnswerJudgement = {
	verdict: 'pass' | 'review';
	mean: number;
	scores: { criterion: string; score: number; reason: string }[];
	missing: string[];
	agents: {
		agent: string;
		use: 'used' | 'partly' | 'not_used' | 'contradicted' | 'not_judged';
		how: string;
	}[];
	issues: string[];
	pass_rule: string;
	model: string;
	rubric: { criterion: string; text: string }[];
};

export type ChatRequest = {
	question: string;
	/**
	 * Stable thread UUID. When supplied, prior completed turns are loaded and
	 * the new turn — including the chart/table bubble, once ready — is
	 * persisted to it. An unknown UUID creates the conversation. Omitting it
	 * runs the question statelessly, with no chart step or history.
	 */
	conversationId?: string | null;
	/** Scope retrieval/SQL to one connected database when multiple are loaded. */
	target_db?: string | null;
	/** Context the agent reads with the question but that is not stored as the person's words (e.g. the screen). */
	evidence?: string | null;
};

/**
 * A graph node starting (`start`) or returning (`end`). Both are sent for
 * every node: the backend can only attach a node's `thought` once it has
 * finished, but waiting for that to show the label would leave the UI naming
 * the *previous* node for the whole time this one runs — a 20s reconstruction
 * displayed as "Validating intent". `phase` is absent on older backends, in
 * which case an event is treated as a plain "next step" as before.
 */
export type StepEvent = {
	type: 'step';
	node: string;
	label: string;
	phase?: 'start' | 'end';
	thought?: string | null;
};

/**
 * The query the agent is about to run, sent once it has cleared syntax and
 * intent validation, so the UI can show it while the database works rather
 * than only alongside the final answer. Drafts that validation rejects are
 * never sent, so what arrives here is always what executes. A query that
 * fails at execution and is rebuilt sends a new event; the newest one wins.
 */
export type SqlEvent = {
	type: 'sql';
	node: string;
	sql: string;
};

/** Shape of the executed SQL result, as returned by `sql_response_from_db`. */
export type SqlResult = string[] | { [key: string]: string }[];

export type ResultEvent = {
	type: 'result';
	answer: {
		response: string;
		sql_code?: string;
		sql_response_from_db?: SqlResult;
		thoughts?: string;
		sidekick?: SidekickInfo;
		message_id?: string | null;
	};
};

export type ErrorEvent = {
	type: 'error';
	message: string;
	/** a Chief of Staff run that stopped because the model was too slow; Try again continues it */
	retry_thread?: string;
};

/**
 * Message 2 — the chart or fallback result table, generated and persisted
 * server-side (see `auto_ontology/server/chat/router.py`'s `_pump`) right after the SQL
 * answer, using the same guarantee as Message 1: it exists whether or not a
 * browser tab is still around to ask for it. Omitted entirely when there was
 * no executed result to visualize.
 */
export type ChartsEvent = {
	type: 'charts';
	content: string;
	sql_response?: string | null;
};

export type ChatStreamEvent =
	| StepEvent
	| SqlEvent
	| ResultEvent
	| ErrorEvent
	| ChartsEvent
	| ToolStepEvent
	| AgentPlanEvent
	| AgentEvent
	| SubtaskEvent;

export type GraphStep = {
	node: string;
	label: string;
	thought?: string | null;
	status: 'completed' | 'active';
	/** a Sidekick tool step: its icon, time, outcome and detail */
	tool?: ToolStepEvent;
};

export type Conversation = {
	id: string;
	title: string;
	messages: ChatMessage[];
	createdAt: number;
};

/** One figure of a chat answer that the Finance Verification Gate checked against its registered metric (spec 1.3). */
export type CheckedFigure = {
	text: string;
	metric: string;
	metric_name?: string | null;
	version?: number | null;
	source_table: string;
	period: string;
	unit: string;
	currency?: string | null;
	verification_id?: string | null;
};

/** The label of a chat answer: every figure checked, some of them, or (absent) none. */
export type AnswerCheck = {
	state: 'checked' | 'partly';
	figures: CheckedFigure[];
	unchecked: string[];
};
