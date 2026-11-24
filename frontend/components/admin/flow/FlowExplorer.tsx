'use client';

/* Admin → Data Operations → Data & AI Flow Explorer (docs/specs/00_MASTER_CLAUDE_CODE_PROMPT_EN.md; the reference
   design in docs/specs/Frontier_Finance_Data_AI_Flow_Explorer_React_Package.zip). Every node, edge and status comes
   from /api/admin/data-ops/flow (auto_ontology/server/flow/): the screen draws what the organisation's records show
   and nothing else — no sample graph, no pretend run. Declared links are dashed, observed ones solid; a module or a
   run without evidence says so instead of filling the map. A node opens a centered pop-up with six tabs. */

import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { Dialog } from '@/components/fpa/ui';
import { AgentAvatar } from '@/components/personal/agents';
import { ModelChain } from '@/components/predict/ModelChain';
import type {
	FlowEdge,
	FlowEvents,
	FlowFacets,
	FlowGraph,
	FlowImpact,
	FlowLink,
	FlowNode,
	FlowNodeDetail,
	FlowRun,
	FlowView,
} from '@/types/flow';
import S from './flow.module.css';
import { failText, plainError } from '@/lib/failText';

const API = '/api/admin/data-ops/flow';
const COLLAPSE = 7; // nodes shown per stage before "+ n more"
const TABS = ['overview', 'quality', 'lineage', 'runs', 'usage', 'access'] as const;
type Tab = (typeof TABS)[number];

class ApiError extends Error {
	constructor(
		public status: number,
		message: string,
		public detail?: unknown,
	) {
		super(message);
	}
}

async function api<T>(path: string, init?: RequestInit): Promise<T> {
	const r = await fetch(`${API}${path}`, { cache: 'no-store', ...init });
	if (!r.ok) {
		const d = await r.json().catch(() => ({}));
		const detail = (d as { detail?: unknown }).detail;
		const msg =
			typeof detail === 'string'
				? detail
				: typeof (detail as { message?: string })?.message === 'string'
					? (detail as { message: string }).message
					: failText(r.status);
		throw new ApiError(r.status, msg, detail);
	}
	return r.json() as Promise<T>;
}

const qs = (p: Record<string, string | number | null | undefined>) =>
	new URLSearchParams(
		Object.entries(p).filter(
			(e): e is [string, string | number] => e[1] != null && e[1] !== '',
		) as [string, string][],
	).toString();

const when = (iso: string | null | undefined) =>
	iso
		? new Date(iso).toLocaleString('en-GB', {
				day: '2-digit',
				month: 'short',
				hour: '2-digit',
				minute: '2-digit',
			})
		: '—';

// ----------------------------------------------------------------------------------------------- icons

const I: Record<string, ReactNode> = {
	db: (
		<>
			<ellipse cx="12" cy="5.5" rx="7" ry="2.6" />
			<path d="M5 5.5v13c0 1.4 3.1 2.6 7 2.6s7-1.2 7-2.6v-13M5 12c0 1.4 3.1 2.6 7 2.6s7-1.2 7-2.6" />
		</>
	),
	flow: <path d="M4 6h5l3 6h4M4 18h5l3-6M16 12h4m-2-2 2 2-2 2" />,
	shield: <path d="M12 3 19 6v5c0 4.4-3 8-7 9.6C8 19 5 15.4 5 11V6zM9 11.5l2 2 4-4" />,
	layers: <path d="m12 3 9 5-9 5-9-5zM3 12.5l9 5 9-5M3 16.5l9 5 9-5" />,
	metric: <path d="M4 19h16M7 16v-5M11 16V7M15 16v-3M19 16V9" />,
	grid: (
		<>
			<rect x="4" y="4" width="7" height="7" rx="1.5" />
			<rect x="13" y="4" width="7" height="7" rx="1.5" />
			<rect x="4" y="13" width="7" height="7" rx="1.5" />
			<rect x="13" y="13" width="7" height="7" rx="1.5" />
		</>
	),
	dash: <path d="M4 5h16v14H4zM4 10h16M10 10v9" />,
	model: <path d="M4 17l5-6 4 3 7-8M15 6h5v5" />,
	tool: (
		<path d="M14.5 4.5a4 4 0 0 0-5 5L4 15l2.5 2.5 5.5-5.5a4 4 0 0 0 5-5l-2.5 2.5-2-.5-.5-2z" />
	),
	run: <path d="M7 5v14l11-7z" />,
	user: (
		<>
			<circle cx="12" cy="8" r="3.5" />
			<path d="M5 20c.9-3.6 3.6-5.5 7-5.5s6.1 1.9 7 5.5" />
		</>
	),
	doc: <path d="M7 3h7l4 4v14H7zM14 3v4h4M9.5 12h6M9.5 15.5h6" />,
	lock: <path d="M7 11V8a5 5 0 0 1 10 0v3M5.5 11h13v9h-13z" />,
	search: <path d="M11 4a7 7 0 1 1 0 14 7 7 0 0 1 0-14zM20 20l-4-4" />,
	help: (
		<path d="M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .8-1 1.5v.7M12 17h.01" />
	),
	impact: <path d="M4 12h4l2-5 4 10 2-5h4" />,
	plus: <path d="M12 5v14M5 12h14" />,
	minus: <path d="M5 12h14" />,
	fit: <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />,
	download: <path d="M12 4v11m-4-4 4 4 4-4M5 19h14" />,
	play: <path d="M8 5v14l11-7z" />,
	pause: <path d="M8 5h3v14H8zM13 5h3v14h-3z" />,
	spark: <path d="M12 3v5M12 16v5M3 12h5M16 12h5M6 6l3 3M15 15l3 3M6 18l3-3M15 9l3-3" />,
};

const icon = (k: string, size = 18) => (
	<svg
		viewBox="0 0 24 24"
		width={size}
		height={size}
		fill="none"
		stroke="currentColor"
		strokeWidth="1.7"
		strokeLinecap="round"
		strokeLinejoin="round"
		aria-hidden="true"
	>
		{I[k]}
	</svg>
);

const KIND_ICON: Record<string, string> = {
	SOURCE_SYSTEM: 'db',
	SOURCE_ASSET: 'db',
	PIPELINE: 'flow',
	PIPELINE_RUN: 'flow',
	RAW_ASSET: 'flow',
	STANDARDIZED_ASSET: 'flow',
	QUALITY_CHECK: 'shield',
	CANDIDATE_DATASET: 'layers',
	WAREHOUSE_TABLE: 'db',
	DATA_PRODUCT: 'layers',
	METRIC: 'metric',
	MODULE: 'grid',
	DASHBOARD: 'dash',
	PREDICTION_MODEL: 'model',
	AGENT: 'user',
	AGENT_RUN: 'run',
	TOOL_INVOCATION: 'tool',
	DATA_RESOURCE: 'db',
	VERIFICATION: 'shield',
	OUTPUT_ARTIFACT: 'doc',
	USER_REQUEST: 'user',
};
const KIND_LABEL: Record<string, string> = {
	SOURCE_SYSTEM: 'Source system',
	SOURCE_ASSET: 'Source table',
	PIPELINE: 'Pipeline',
	RAW_ASSET: 'Raw data',
	STANDARDIZED_ASSET: 'Standardised data',
	QUALITY_CHECK: 'Quality checks',
	CANDIDATE_DATASET: 'Candidate dataset',
	WAREHOUSE_TABLE: 'Warehouse table',
	DATA_PRODUCT: 'Data product',
	METRIC: 'Metric',
	MODULE: 'Module',
	DASHBOARD: 'Dashboard',
	PREDICTION_MODEL: 'Prediction model',
	AGENT: 'Agent',
	AGENT_RUN: 'Agent run',
	TOOL_INVOCATION: 'Tool call',
	DATA_RESOURCE: 'Data resource',
	OUTPUT_ARTIFACT: 'Output',
	USER_REQUEST: 'Request',
};
const FILTERS: { id: string; label: string; kinds: string[] }[] = [
	{
		id: 'sources',
		label: 'Data sources',
		kinds: [
			'SOURCE_SYSTEM',
			'SOURCE_ASSET',
			'PIPELINE',
			'RAW_ASSET',
			'STANDARDIZED_ASSET',
			'QUALITY_CHECK',
			'WAREHOUSE_TABLE',
			'CANDIDATE_DATASET',
			'DATA_RESOURCE',
		],
	},
	{ id: 'modules', label: 'Modules', kinds: ['MODULE'] },
	{ id: 'dashboards', label: 'Dashboards', kinds: ['DASHBOARD'] },
	{ id: 'agents', label: 'Agents', kinds: ['AGENT', 'AGENT_RUN', 'TOOL_INVOCATION'] },
];
const FOCUS_KINDS = [
	['MODULE', 'Modules'],
	['AGENT', 'Agents'],
	['DASHBOARD', 'Dashboards'],
	['SOURCE_SYSTEM', 'Data sources'],
] as const;
const EVIDENCE: Record<string, string> = {
	OBSERVED: 'Observed',
	DECLARED: 'Configured',
	DERIVED: 'Derived',
	PROPOSED: 'Proposed',
	PARTIAL: 'Partial',
	UNKNOWN: 'Unknown',
	REDACTED: 'Restricted',
};
const EDGE_CLASS: Record<string, string> = {
	observed_execution: 'Observed',
	observed_data_access: 'Observed read',
	declared_config: 'Configured',
	derived_from_definition: 'Derived',
	candidate_proposal: 'Candidate',
	not_verified: 'Unknown',
};
const WARNING_LABEL: Record<string, string> = {
	NO_EVIDENCE_YET: 'No evidence yet',
	SLA_NOT_DEFINED: 'No freshness SLA',
	DASHBOARD_USAGE_NOT_OBSERVED: 'Dashboard use not logged',
	NO_AGENT_EVENTS: 'No agent events',
	TRACE_NOT_AVAILABLE: 'Trace not available',
	TRACE_PARTIAL: 'Trace partial',
	LINEAGE_PARTIAL: 'Lineage partial',
	SOURCE_NOT_AVAILABLE: 'Source unavailable',
	CLASSIFICATION_UNAVAILABLE: 'Classification unavailable',
	GRAPH_TRUNCATED: 'Graph truncated',
};

/** the one status a node's dot shows: quality when the overlay is on, else processing */
function dot(n: FlowNode, quality: boolean): { tone: string; label: string } {
	const v = quality ? n.quality_status : n.processing_status;
	const tone =
		v === 'PASS' || v === 'SUCCEEDED' || v === 'NO_CHANGE'
			? 'ok'
			: v === 'FAILED' || v === 'BLOCKED' || v === 'QUARANTINED'
				? 'bad'
				: v === 'WARN' || v === 'RUNNING'
					? 'warn'
					: v === 'NOT_APPLICABLE'
						? 'none'
						: 'unknown';
	return {
		tone,
		label: `${quality ? 'Quality' : 'Processing'}: ${v.replace(/_/g, ' ').toLowerCase()}`,
	};
}

// ----------------------------------------------------------------------------------------------- the page

type Params = {
	view: FlowView;
	module: string;
	agent: string;
	run: string;
	subject: string;
	depth: number;
	asOf: string;
	/** one module, agent, dashboard or source: the map shows only it, what feeds it and what it feeds */
	focus: string;
};

export function FlowExplorer() {
	const router = useRouter();
	const pathname = usePathname();
	const search = useSearchParams();
	const params: Params = {
		view: ((search.get('view') as FlowView) || 'module') as FlowView,
		module: search.get('module_id') ?? '',
		agent: search.get('agent_id') ?? '',
		run: search.get('run_id') ?? '',
		subject: search.get('subject_id') ?? '',
		depth: Number(search.get('depth') ?? 3) || 3,
		asOf: search.get('as_of') ?? '',
		focus: search.get('focus') ?? '',
	};
	const set = useCallback(
		(patch: Partial<Record<string, string | number>>) => {
			const next = new URLSearchParams(search.toString());
			for (const [k, v] of Object.entries(patch)) {
				if (v === '' || v == null) next.delete(k);
				else next.set(k, String(v));
			}
			router.replace(`${pathname}?${next.toString()}`, { scroll: false });
		},
		[pathname, router, search],
	);

	const [facets, setFacets] = useState<FlowFacets | null>(null);
	const [facetsError, setFacetsError] = useState<ApiError | null>(null);
	// a graph result belongs to the query (and reload) it was fetched for; a new query shows nothing stale
	const [result, setResult] = useState<{
		key: string;
		graph?: FlowGraph;
		error?: ApiError;
	} | null>(null);
	const [reload, setReload] = useState(0);
	const [runs, setRuns] = useState<FlowRun[] | null>(null);
	const [help, setHelp] = useState(false);
	const [open, setOpen] = useState<string | null>(null);
	// the selection and its impact belong to one graph result
	const [pick, setPick] = useState<{ key: string; id: string; impact: FlowImpact | null } | null>(
		null,
	);
	const [quality, setQuality] = useState(true);
	// node types switched off on the map (owner, 20 Nov 2026: filters for agents, modules, data sources and dashboards)
	const [off, setOff] = useState<Set<string>>(new Set());
	const [query, setQuery] = useState('');
	const [zoom, setZoom] = useState(1);
	const [notice, setNotice] = useState<string | null>(null);
	const [replay, setReplay] = useState<{ key: string; ref: string | null } | null>(null);

	useEffect(() => {
		let live = true;
		api<FlowFacets>(`/facets?${qs({ as_of: params.asOf })}`)
			.then((f) => live && setFacets(f))
			.catch((e: ApiError) => live && setFacetsError(e));
		return () => {
			live = false;
		};
	}, [params.asOf]);

	// a view's default selection once the facets are known
	const moduleId = params.module || facets?.modules[0]?.id || '';
	const agentId = params.agent || facets?.agents[0]?.id || '';
	const subjectId = params.subject || facets?.lineage_subjects[0]?.id || '';
	const graphQuery = useMemo(() => {
		if (!facets) return null;
		if (params.view === 'module')
			return moduleId
				? qs({ view: 'module', module_id: moduleId, as_of: params.asOf })
				: null;
		if (params.view === 'agent')
			return qs({ view: 'agent', agent_id: agentId, run_id: params.run, as_of: params.asOf });
		return subjectId
			? qs({
					view: 'lineage',
					subject_id: subjectId,
					depth: params.depth,
					as_of: params.asOf,
				})
			: null;
	}, [facets, params.view, params.run, params.asOf, params.depth, moduleId, agentId, subjectId]);

	const graphKey = graphQuery ? `${graphQuery}#${reload}` : '';
	useEffect(() => {
		if (!graphQuery) return;
		let live = true;
		const key = `${graphQuery}#${reload}`;
		api<FlowGraph>(`/graph?${graphQuery}`)
			.then((g) => live && setResult({ key, graph: g }))
			.catch((e: ApiError) => live && setResult({ key, error: e }));
		return () => {
			live = false;
		};
	}, [graphQuery, reload]);
	const current = result?.key === graphKey ? result : null;
	const graph = current?.graph ?? null;
	const graphError = current?.error ?? null;
	const loading = !!graphQuery && !current;
	const selected = pick?.key === graphKey ? pick.id : null;
	const impact = pick?.key === graphKey ? pick.impact : null;
	const focus = graph?.nodes.some((n) => n.id === params.focus) ? params.focus : '';
	const shownGraph = useMemo(() => {
		if (!graph || (!off.size && !focus)) return graph;
		const hide = new Set(FILTERS.filter((f) => off.has(f.id)).flatMap((f) => f.kinds));
		// focus (owner, 20 Nov 2026: "filter on one agent or module and see only that"): the item, everything
		// upstream of it and everything downstream of it — not its siblings
		let keep: Set<string> | null = null;
		if (focus) {
			keep = new Set([focus]);
			for (const dir of ['up', 'down'] as const) {
				const todo = [focus];
				const seen = new Set([focus]);
				while (todo.length) {
					const id = todo.pop()!;
					for (const e of graph.edges) {
						const next =
							dir === 'down'
								? e.from === id
									? e.to
									: null
								: e.to === id
									? e.from
									: null;
						if (next && !seen.has(next)) {
							seen.add(next);
							keep.add(next);
							todo.push(next);
						}
					}
				}
			}
		}
		const nodes = graph.nodes.filter((n) => !hide.has(n.kind) && (!keep || keep.has(n.id)));
		const ids = new Set(nodes.map((n) => n.id));
		return {
			...graph,
			nodes,
			edges: graph.edges.filter((e) => ids.has(e.from) && ids.has(e.to)),
		};
	}, [graph, off, focus]);
	const replayAt = replay?.key === graphKey ? replay.ref : null;
	const onReplayStep = useCallback(
		(ref: string | null) => setReplay({ key: graphKey, ref }),
		[graphKey],
	);

	useEffect(() => {
		if (params.view !== 'agent' || !agentId) return;
		let live = true;
		api<{ runs: FlowRun[] }>(`/agent-runs?${qs({ agent_id: agentId, limit: 30 })}`)
			.then((r) => live && setRuns(r.runs))
			.catch(() => live && setRuns([]));
		return () => {
			live = false;
		};
	}, [params.view, agentId]);

	// the whole lineage of a node (owner, 20 Nov 2026): where its data comes from (upstream, to the source systems)
	// and what it reaches (downstream), walked from the same graph and drawn together
	const showImpact = useCallback(
		(nodeId: string) => {
			if (!graphQuery) return;
			setPick({ key: graphKey, id: nodeId, impact: null });
			const base = Object.fromEntries(new URLSearchParams(graphQuery));
			const walk = (direction: 'upstream' | 'downstream') =>
				api<FlowImpact>(
					`/impact?${qs({ ...base, node_id: nodeId, direction, max_depth: 6 })}`,
				);
			Promise.all([walk('upstream'), walk('downstream')])
				.then(([up, down]) => {
					const seen = new Set<string>();
					const affected = [...up.affected, ...down.affected].filter((a) =>
						seen.has(a.id) ? false : (seen.add(a.id), true),
					);
					const r: FlowImpact = {
						...down,
						affected,
						confirmed: up.confirmed + down.confirmed,
						possible: up.possible + down.possible,
						unknown: up.unknown + down.unknown,
					};
					setPick({ key: graphKey, id: nodeId, impact: r });
					setNotice(
						affected.length
							? `Full lineage: ${up.affected.length} upstream (where the data comes from) and ${down.affected.length} downstream highlighted`
							: 'No lineage of this node is recorded',
					);
				})
				.catch((e: ApiError) => setNotice(plainError(e)));
		},
		[graphQuery, graphKey],
	);
	useEffect(() => {
		if (!notice) return;
		const t = setTimeout(() => setNotice(null), 3600);
		return () => clearTimeout(t);
	}, [notice]);

	const exportMap = async () => {
		if (!graph || !graphQuery) return;
		const base = Object.fromEntries(new URLSearchParams(graphQuery));
		try {
			const body = {
				...base,
				depth: Number(base.depth ?? 3),
				graph_version: graph.graph_version,
			};
			const out = await api<Record<string, unknown>>('/export', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify(body),
			});
			const blob = new Blob([JSON.stringify(out, null, 2)], { type: 'application/json' });
			const a = document.createElement('a');
			a.href = URL.createObjectURL(blob);
			a.download = `flow-${graph.view}-${graph.graph_version}.json`;
			a.click();
			URL.revokeObjectURL(a.href);
			setNotice('Exported the authorised view with its evidence labels');
		} catch (e) {
			const err = e as ApiError;
			setNotice(
				err.status === 409
					? 'The graph changed since you loaded it — refreshed; export again.'
					: err.message,
			);
			if (err.status === 409) setReload((x) => x + 1);
		}
	};

	if (facetsError) {
		return (
			<div className={S.page}>
				<Hero org={null} />
				<State
					tone={facetsError.status === 403 ? 'lock' : 'error'}
					title={
						facetsError.status === 403
							? 'Administrators only'
							: facetsError.status === 404
								? 'The Flow Explorer is switched off'
								: 'The Flow Explorer is unavailable'
					}
					text={
						facetsError.status === 403
							? 'The Data & AI Flow Explorer is for administrators of your organisation.'
							: facetsError.message
					}
				/>
			</div>
		);
	}

	const match = (n: FlowNode) =>
		!query.trim() ||
		n.label.toLowerCase().includes(query.trim().toLowerCase()) ||
		n.subtitle.toLowerCase().includes(query.trim().toLowerCase());
	const empty =
		graph &&
		graph.warnings.some(
			(w) => w.code === 'NO_EVIDENCE_YET' || w.code === 'TRACE_NOT_AVAILABLE',
		) &&
		graph.nodes.length <= 2;

	return (
		<div className={S.page}>
			<Hero org={facets?.organisation ?? null} graph={graph} />

			<div className={S.viewRow}>
				<div className={S.viewTabs} role="tablist" aria-label="View">
					{(
						[
							['module', 'Module View', 'grid'],
							['agent', 'Agent View', 'user'],
							['lineage', 'Data Lineage', 'flow'],
						] as const
					).map(([v, label, ic]) => (
						<button
							key={v}
							role="tab"
							aria-selected={params.view === v}
							className={`${S.viewTab} ${params.view === v ? S.viewTabOn : ''}`}
							onClick={() => set({ view: v, run_id: '', focus: '' })}
						>
							{icon(ic, 17)}
							{label}
						</button>
					))}
				</div>
				<span
					className={S.liveNote}
					title={
						graph ? `graph ${graph.graph_version} · ${graph.policy_version}` : undefined
					}
				>
					<i className={S.liveDot} />
					Server evidence · {graph ? `generated ${when(graph.as_of)}` : 'loading'}
				</span>
			</div>

			<div className={S.filters}>
				{params.view === 'module' && facets && (
					<label className={S.field}>
						<span>Business module</span>
						<select
							value={moduleId}
							onChange={(e) => set({ module_id: e.target.value, focus: '' })}
						>
							<optgroup label="Product modules">
								{facets.modules.map((m, i) => (
									<option key={m.id} value={m.id}>
										{String(i + 1).padStart(2, '0')} · {m.label}
										{m.evidence === 'NO_EVIDENCE_YET'
											? ' — no evidence yet'
											: ''}
									</option>
								))}
							</optgroup>
							{facets.unmapped_module_folders.length > 0 && (
								<optgroup label="Active, not mapped to a product module">
									{facets.unmapped_module_folders.map((m) => (
										<option key={m.id} value={m.id}>
											{m.label}
										</option>
									))}
								</optgroup>
							)}
						</select>
					</label>
				)}
				{params.view === 'agent' && facets && (
					<>
						<label className={S.field}>
							<span>Agent identity</span>
							<select
								value={agentId}
								onChange={(e) =>
									set({ agent_id: e.target.value, run_id: '', focus: '' })
								}
							>
								{facets.agents.map((a) => (
									<option key={a.id} value={a.id}>
										{a.name}
										{a.enabled ? '' : ' (switched off)'}
									</option>
								))}
							</select>
						</label>
						<label className={S.field}>
							<span>Recorded run</span>
							<select
								value={params.run}
								onChange={(e) => set({ run_id: e.target.value })}
							>
								<option value="">Configured only (no run)</option>
								{(runs ?? []).map((r) => (
									<option key={r.run_id} value={r.run_id}>
										{when(r.started_at)} · {r.status} · {r.agents.length} agent
										{r.agents.length === 1 ? '' : 's'}
									</option>
								))}
							</select>
						</label>
					</>
				)}
				{params.view === 'lineage' && facets && (
					<>
						<label className={S.field}>
							<span>Trace</span>
							<select
								value={subjectId}
								onChange={(e) => set({ subject_id: e.target.value })}
							>
								{[
									'DATA_PRODUCT',
									'METRIC',
									'CANDIDATE_DATASET',
									'PREDICTION_MODEL',
									'WAREHOUSE_TABLE',
									'SOURCE_ASSET',
								].map((k) => {
									const items = facets.lineage_subjects.filter(
										(s) => s.kind === k,
									);
									return items.length ? (
										<optgroup key={k} label={KIND_LABEL[k] + 's'}>
											{items.map((s) => (
												<option key={s.id} value={s.id}>
													{s.label}
												</option>
											))}
										</optgroup>
									) : null;
								})}
							</select>
						</label>
						<label className={S.field}>
							<span>Depth</span>
							<select
								value={params.depth}
								onChange={(e) => set({ depth: e.target.value })}
							>
								{[1, 2, 3, 4, 5, 6].map((d) => (
									<option key={d} value={d}>
										{d} hop{d === 1 ? '' : 's'}
									</option>
								))}
							</select>
						</label>
					</>
				)}
				<span className={S.sep} />
				<label className={S.field} title={facets?.entities_reason}>
					<span>Entity</span>
					<select disabled value="all" aria-describedby="flow-entity-note">
						<option value="all">All entities</option>
					</select>
				</label>
				<label
					className={S.field}
					title="Only pipeline runs started on or before this date count"
				>
					<span>As of</span>
					<input
						type="date"
						value={params.asOf}
						max={new Date().toISOString().slice(0, 10)}
						onChange={(e) => set({ as_of: e.target.value })}
					/>
				</label>
				<button className={S.helpLink} onClick={() => setHelp(true)}>
					{icon('help', 16)}
					How to read this map
				</button>
				<span id="flow-entity-note" className={S.srOnly}>
					{facets?.entities_reason}
				</span>
			</div>

			{graph && <Kpis graph={graph} />}

			<section className={S.mapCard} aria-label="Visual dependency map">
				<header className={S.mapHead}>
					<div>
						<h2>Visual dependency map</h2>
						<p>{scopeLine(graph, facets, params, moduleId, agentId, subjectId)}</p>
					</div>
					<div className={S.tools}>
						<label className={S.search}>
							{icon('search', 15)}
							<input
								value={query}
								onChange={(e) => setQuery(e.target.value)}
								placeholder="Find any node…"
								aria-label="Find a node"
							/>
						</label>
						<button
							className={`${S.tool} ${impact ? S.toolOn : ''}`}
							disabled={!selected && !impact}
							onClick={() =>
								impact ? setPick(null) : selected && showImpact(selected)
							}
							title={
								selected
									? 'Highlight the whole lineage: where its data comes from and what it reaches'
									: 'Select a node first'
							}
						>
							{icon('impact', 15)}
							Impact
						</button>
						<button
							className={`${S.tool} ${quality ? S.toolOn : ''}`}
							onClick={() => setQuality((q) => !q)}
							aria-pressed={quality}
						>
							{icon('shield', 15)}
							Quality
						</button>
						<span className={S.toolSep} />
						<button
							className={S.iconBtn}
							onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.1).toFixed(2)))}
							aria-label="Zoom out"
						>
							{icon('minus', 15)}
						</button>
						<span className={S.zoom}>{Math.round(zoom * 100)}%</span>
						<button
							className={S.iconBtn}
							onClick={() => setZoom((z) => Math.min(1.6, +(z + 0.1).toFixed(2)))}
							aria-label="Zoom in"
						>
							{icon('plus', 15)}
						</button>
						<button
							className={S.iconBtn}
							onClick={() => setZoom(1)}
							aria-label="Fit to view"
						>
							{icon('fit', 15)}
						</button>
					</div>
				</header>
				{loading && !graph && (
					<div className={S.loading}>Reading the organisation&apos;s records…</div>
				)}
				{graphError && (
					<State
						tone={graphError.status === 403 ? 'lock' : 'error'}
						title={
							graphError.status === 404
								? 'Not found in your organisation'
								: graphError.status === 503
									? 'A data source is unavailable'
									: 'The map could not be loaded'
						}
						text={graphError.message}
					/>
				)}
				{graph && (
					<div className={S.filters} role="group" aria-label="Show on the map">
						<label className={S.field}>
							<span>Only</span>
							<select
								value={focus}
								onChange={(e) => set({ focus: e.target.value })}
								aria-label="Show only one module, agent, dashboard or source"
							>
								<option value="">Everything on the map</option>
								{FOCUS_KINDS.map(([k, label]) => {
									const items = graph.nodes
										.filter((n) => n.kind === k)
										.sort((a, b) => a.label.localeCompare(b.label));
									return items.length ? (
										<optgroup key={k} label={label}>
											{items.map((n) => (
												<option key={n.id} value={n.id}>
													{n.label}
												</option>
											))}
										</optgroup>
									) : null;
								})}
							</select>
						</label>
						{FILTERS.map((f) => {
							const n = graph.nodes.filter((x) => f.kinds.includes(x.kind)).length;
							const on = !off.has(f.id);
							return (
								<button
									key={f.id}
									type="button"
									className={`${S.filter} ${on ? S.filterOn : ''}`}
									aria-pressed={on}
									disabled={!n}
									onClick={() =>
										setOff((o) => {
											const x = new Set(o);
											if (x.has(f.id)) x.delete(f.id);
											else x.add(f.id);
											return x;
										})
									}
								>
									{f.label} <span>{n}</span>
								</button>
							);
						})}
					</div>
				)}
				{graph && (
					<Canvas
						graph={shownGraph ?? graph}
						zoom={zoom}
						quality={quality}
						match={match}
						selected={selected}
						impact={impact}
						replayAt={replayAt}
						empty={!!empty}
						onSelect={(id) => {
							setPick({ key: graphKey, id, impact: null });
							setOpen(id);
						}}
					/>
				)}
				<footer className={S.legend}>
					<span>
						<i className={`${S.lg} ${S.lgObserved}`} />
						Observed
					</span>
					<span>
						<i className={`${S.lg} ${S.lgDerived}`} />
						Derived from a definition
					</span>
					<span>
						<i className={`${S.lg} ${S.lgDeclared}`} />
						Configured (not proof of use)
					</span>
					<span>
						<i className={`${S.lg} ${S.lgUnknown}`} />
						Unknown / candidate
					</span>
					<span>
						<i className={S.lgSel} />
						Selected / impact
					</span>
					<span className={S.legendGrow}>Scroll inside the map to see the full flow</span>
					<button className={S.export} onClick={exportMap} disabled={!graph}>
						{icon('download', 15)}
						Export map
					</button>
				</footer>
			</section>

			{graph && graph.warnings.length > 0 && (
				<section className={S.coverage} aria-label="Coverage and missing evidence">
					<h3>Coverage &amp; missing evidence</h3>
					<ul>
						{graph.warnings.map((w) => (
							<li key={w.code + w.message}>
								<b>{WARNING_LABEL[w.code] ?? w.code}</b>
								<span>{w.message}</span>
							</li>
						))}
					</ul>
				</section>
			)}

			{params.view === 'agent' && graph && (
				<Replay
					key={params.run || 'none'}
					runId={params.run || null}
					graph={graph}
					onStep={onReplayStep}
				/>
			)}

			{open && graphQuery && graph && (
				<NodePopup
					nodeId={open}
					graphQuery={graphQuery}
					fallback={graph.nodes.find((n) => n.id === open) ?? null}
					onClose={() => setOpen(null)}
					onImpact={(id) => {
						setOpen(null);
						showImpact(id);
					}}
				/>
			)}
			{help && <QuickHelp onClose={() => setHelp(false)} />}
			{notice && (
				<div className={S.toast} role="status">
					{icon('impact', 15)}
					{notice}
				</div>
			)}
		</div>
	);
}

function scopeLine(
	graph: FlowGraph | null,
	facets: FlowFacets | null,
	p: Params,
	moduleId: string,
	agentId: string,
	subjectId: string,
): string {
	if (!facets) return 'Loading…';
	const org = facets.organisation;
	const asOf = p.asOf ? ` · runs up to ${p.asOf}` : '';
	if (p.view === 'module') {
		const m =
			facets.modules.find((x) => x.id === moduleId) ??
			facets.unmapped_module_folders.find((x) => x.id === moduleId);
		return `${m?.label ?? moduleId} · ${org} · all entities${asOf}`;
	}
	if (p.view === 'agent') {
		const a = facets.agents.find((x) => x.id === agentId);
		return `${a?.name ?? agentId} · ${p.run ? `run ${p.run.slice(0, 11)}… · ${graph?.trace_completeness ?? ''}` : 'configured rights and recent observed reads'} · ${org}`;
	}
	const s = facets.lineage_subjects.find((x) => x.id === subjectId);
	return `${s?.label ?? '—'} · ${p.depth} hops up and down · ${org}${asOf}`;
}

// ----------------------------------------------------------------------------------------------- hero, KPIs, states

function Hero({ org, graph }: { org: string | null; graph?: FlowGraph | null }) {
	return (
		<header className={S.hero}>
			<div>
				<p className={S.eyebrow}>
					{icon('spark', 14)}
					Finance data · Business context · AI execution
				</p>
				<h1>Data &amp; AI Flow Explorer</h1>
				<p className={S.lede}>
					See how information moves from source systems to financial decisions — across
					modules, datasets, models and AI agents{org ? ` in ${org}` : ''}. Every link is
					drawn from a recorded run, a definition or a configuration, and says which.
				</p>
			</div>
			<div className={S.heroSide}>
				<span className={S.heroBadge}>
					{graph?.data_as_of
						? `Latest evidence ${when(graph.data_as_of)}`
						: 'No observation time yet'}
				</span>
				<span className={S.heroBadge}>
					Orchestrator:{' '}
					{graph?.coverage?.orchestrator === 'DAGSTER_UP'
						? 'Dagster (running)'
						: graph?.coverage?.orchestrator === 'DAGSTER_UNREACHABLE'
							? 'Dagster (not reachable now)'
							: 'not configured'}
				</span>
			</div>
		</header>
	);
}

function Kpis({ graph }: { graph: FlowGraph }) {
	const k = graph.summary.by_kind;
	const n = (...kinds: string[]) => kinds.reduce((a, x) => a + (k[x] ?? 0), 0);
	const obs = (...kinds: string[]) =>
		graph.nodes.filter((x) => kinds.includes(x.kind) && x.evidence_state === 'OBSERVED').length;
	let items: [string, string, string | number, string][];
	if (graph.view === 'agent') {
		const reads = graph.edges.filter((e) => e.evidence_class === 'observed_data_access').length;
		const calls = graph.edges.filter((e) => e.relation === 'INVOKED_TOOL').length;
		const configured = graph.edges.filter((e) => e.relation === 'CONFIGURED_TOOL').length;
		items = [
			['user', 'Agents', n('AGENT'), `${obs('AGENT')} observed in a run`],
			[
				'tool',
				graph.scope.run_id ? 'Tool calls recorded' : 'Configured tools',
				graph.scope.run_id ? calls : configured,
				!graph.scope.run_id
					? 'declared, not proof of use'
					: graph.trace_completeness === 'PARTIAL'
						? 'from the chat’s saved step list, not the ledger'
						: 'from the capability ledger',
			],
			[
				'db',
				'Data reads observed',
				reads,
				reads ? 'resolved by the executing tool' : 'none recorded',
			],
			[
				'run',
				'Trace',
				graph.scope.run_id
					? (graph.trace_completeness ?? '—').replace('_', ' ').toLowerCase()
					: 'configured view',
				graph.scope.run_id ? 'per recorded run' : 'select a recorded run to replay',
			],
		];
	} else if (graph.view === 'lineage') {
		const reach = Object.values(graph.reach ?? {});
		items = [
			[
				'flow',
				'Upstream',
				reach.filter((r) => r.direction === 'upstream').length,
				'sources and transformations',
			],
			[
				'layers',
				'Downstream',
				reach.filter((r) => r.direction === 'downstream').length,
				'consumers reached',
			],
			[
				'shield',
				'Confirmed paths',
				reach.filter((r) => r.certainty === 'confirmed').length,
				'every link recorded or defined',
			],
			[
				'help',
				'Possible / unknown',
				reach.filter((r) => r.certainty !== 'confirmed').length,
				'at least one weak link',
			],
		];
	} else {
		items = [
			['db', 'Source systems', n('SOURCE_SYSTEM'), `${n('SOURCE_ASSET')} source tables`],
			[
				'flow',
				'Processing stages',
				n('PIPELINE', 'RAW_ASSET', 'STANDARDIZED_ASSET'),
				`${obs('PIPELINE', 'RAW_ASSET', 'STANDARDIZED_ASSET')} observed in a run`,
			],
			[
				'layers',
				'Data products mapped',
				n('DATA_PRODUCT', 'CANDIDATE_DATASET'),
				`${graph.nodes.filter((x) => x.certification_state === 'CERTIFIED').length} certified`,
			],
			[
				'user',
				'Downstream consumers',
				n('DASHBOARD', 'PREDICTION_MODEL', 'AGENT'),
				`${n('METRIC')} metrics in between`,
			],
		];
	}
	return (
		<div className={S.kpis}>
			{items.map(([ic, label, value, sub]) => (
				<div key={label} className={S.kpi}>
					<span className={S.kpiIcon}>{icon(ic, 20)}</span>
					<div>
						<b>{value}</b>
						<span>{label}</span>
						<small>{sub}</small>
					</div>
				</div>
			))}
		</div>
	);
}

function State({
	tone,
	title,
	text,
}: {
	tone: 'lock' | 'error' | 'empty';
	title: string;
	text: string;
}) {
	return (
		<div
			className={`${S.state} ${tone === 'error' ? S.stateError : ''}`}
			role={tone === 'error' ? 'alert' : undefined}
		>
			<span className={S.stateIcon}>
				{icon(tone === 'lock' ? 'lock' : tone === 'error' ? 'help' : 'grid', 22)}
			</span>
			<b>{title}</b>
			<p>{text}</p>
		</div>
	);
}

// ----------------------------------------------------------------------------------------------- the canvas

function Canvas({
	graph,
	zoom,
	quality,
	match,
	selected,
	impact,
	replayAt,
	empty,
	onSelect,
}: {
	graph: FlowGraph;
	zoom: number;
	quality: boolean;
	match: (n: FlowNode) => boolean;
	selected: string | null;
	impact: FlowImpact | null;
	replayAt: string | null;
	empty: boolean;
	onSelect: (id: string) => void;
}) {
	const inner = useRef<HTMLDivElement>(null);
	const refs = useRef(new Map<string, HTMLButtonElement>());
	const [open, setOpen] = useState<Set<string>>(new Set());
	const [paths, setPaths] = useState<{ e: FlowEdge; d: string }[]>([]);
	const [size, setSize] = useState({ w: 0, h: 0 });

	// stages without a node are not drawn as columns; they are named under the map instead
	const stages = graph.stages.filter((s) => s.count > 0);
	const emptyStages = graph.stages.filter((s) => s.count === 0).map((s) => s.label);
	// each column ordered by where its neighbours sit (barycentre, left to right, then back), so lines cross less;
	// the server's order (flow order within a stage, then name) breaks ties
	const byStage = useMemo(() => {
		const cols = graph.stages.map((st) => graph.nodes.filter((n) => n.stage === st.id));
		const pos = new Map<string, number>();
		const place = () => cols.forEach((c) => c.forEach((n, k) => pos.set(n.id, k)));
		place();
		const nbr = new Map<string, string[]>();
		for (const e of graph.edges) {
			nbr.set(e.from, [...(nbr.get(e.from) ?? []), e.to]);
			nbr.set(e.to, [...(nbr.get(e.to) ?? []), e.from]);
		}
		const colOf = new Map<string, number>();
		cols.forEach((c, i) => c.forEach((n) => colOf.set(n.id, i)));
		const sweep = (order: number[], side: (i: number, j: number) => boolean) => {
			for (const i of order) {
				const score = (n: FlowNode) => {
					const all = nbr.get(n.id) ?? [];
					const ns = all.filter((x) => side(i, colOf.get(x) ?? i));
					if (ns.length) return ns.reduce((a, x) => a + (pos.get(x) ?? 0), 0) / ns.length;
					// linked only inside its column (a system and its tables, raw before silver): just above them
					const same = all.filter((x) => colOf.get(x) === i);
					if (same.length) return Math.min(...same.map((x) => pos.get(x) ?? 0)) - 0.5;
					return pos.get(n.id) ?? 0;
				};
				const base = new Map(cols[i].map((n, k) => [n.id, k]));
				cols[i] = [...cols[i]].sort(
					(a, b) => score(a) - score(b) || (base.get(a.id) ?? 0) - (base.get(b.id) ?? 0),
				);
				cols[i].forEach((n, k) => pos.set(n.id, k));
			}
		};
		const idx = cols.map((_, i) => i);
		sweep(idx.slice(1), (i, j) => j < i);
		sweep(idx.slice(0, -1).reverse(), (i, j) => j > i);
		const m = new Map<string, FlowNode[]>();
		graph.stages.forEach((st, i) => m.set(st.id, cols[i]));
		return m;
	}, [graph.nodes, graph.edges, graph.stages]);
	const affected = useMemo(
		() => new Map((impact?.affected ?? []).map((a) => [a.id, a.certainty])),
		[impact],
	);
	const focus = new Set(graph.focus);

	const visible = useMemo(() => {
		const out = new Set<string>();
		for (const s of graph.stages) {
			const items = byStage.get(s.id) ?? [];
			const show =
				open.has(s.id) || items.length <= COLLAPSE + 1 ? items : items.slice(0, COLLAPSE);
			show.forEach((n) => out.add(n.id));
		}
		return out;
	}, [byStage, graph.stages, open]);

	const measure = useCallback(() => {
		const box = inner.current;
		if (!box) return;
		const r0 = box.getBoundingClientRect();
		// screen px per layout px: the map's own zoom times the person's desktop scale (CSS zoom on <html>)
		const z = r0.width / (box.offsetWidth || 1) || 1;
		const pos = (id: string) => {
			const el = refs.current.get(id);
			if (!el) return null;
			const r = el.getBoundingClientRect();
			return {
				l: (r.left - r0.left) / z,
				r: (r.right - r0.left) / z,
				y: (r.top - r0.top + r.height / 2) / z,
			};
		};
		const out: { e: FlowEdge; d: string }[] = [];
		for (const e of graph.edges) {
			if (!visible.has(e.from) || !visible.has(e.to)) continue;
			const a = pos(e.from);
			const b = pos(e.to);
			if (!a || !b) continue;
			if (Math.abs(a.l - b.l) < 4) {
				// within one column: a small arc on its left side
				const bow = 22 + Math.min(40, Math.abs(b.y - a.y) / 6);
				out.push({
					e,
					d: `M${a.l},${a.y} C${a.l - bow},${a.y} ${b.l - bow},${b.y} ${b.l},${b.y}`,
				});
				continue;
			}
			const forward = b.l >= a.r - 4;
			const x1 = forward ? a.r : a.l;
			const x2 = forward ? b.l : b.r;
			const dx = Math.max(40, Math.abs(x2 - x1) / 2);
			const c1 = forward ? x1 + dx : x1 - dx;
			const c2 = forward ? x2 - dx : x2 + dx;
			out.push({ e, d: `M${x1},${a.y} C${c1},${a.y} ${c2},${b.y} ${x2},${b.y}` });
		}
		setPaths(out);
		// the drawing area covers every card and every line (an svg clips what lies outside its own box)
		const right = Math.max(
			0,
			...[...refs.current.values()].map((el) => el.offsetLeft + el.offsetWidth),
		);
		setSize({ w: Math.max(box.scrollWidth, right) + 80, h: box.scrollHeight + 40 });
	}, [graph.edges, visible]);

	// the lines follow the laid-out cards: measured on the next frame and whenever the map resizes
	useEffect(() => {
		const raf = requestAnimationFrame(measure);
		const ro = new ResizeObserver(() => measure());
		if (inner.current) ro.observe(inner.current);
		refs.current.forEach((el) => ro.observe(el)); // a card that grows (a font arriving) moves its lines
		let live = true;
		document.fonts?.ready.then(() => live && measure());
		return () => {
			live = false;
			cancelAnimationFrame(raf);
			ro.disconnect();
		};
	}, [measure]);

	const lit = (id: string) =>
		id === selected ||
		affected.has(id) ||
		(replayAt != null && graph.nodes.find((n) => n.id === id)?.ref === replayAt);

	return (
		<div className={S.canvasWrap}>
			<div className={S.canvas} style={{ ['--z' as string]: zoom }}>
				<div ref={inner} className={S.inner} style={{ transform: `scale(${zoom})` }}>
					<svg
						className={S.edges}
						width={size.w}
						height={size.h}
						viewBox={`0 0 ${size.w || 1} ${size.h || 1}`}
						style={{ width: size.w, height: size.h }}
						aria-hidden="true"
					>
						{paths.map(({ e, d }) => {
							const hot =
								(lit(e.from) && lit(e.to)) ||
								(selected != null &&
									(e.from === selected || e.to === selected) &&
									!impact);
							return (
								<path
									key={e.id}
									d={d}
									className={`${S.edge} ${S['e_' + e.evidence_class]} ${e.certainty !== 'confirmed' ? S.eWeak : ''} ${hot ? S.eHot : ''}`}
								>
									<title>{`${e.relation.replace(/_/g, ' ').toLowerCase()} · ${EDGE_CLASS[e.evidence_class]} · ${e.certainty}${e.missing_evidence_reason ? ` · ${e.missing_evidence_reason}` : ''}`}</title>
								</path>
							);
						})}
					</svg>
					{stages.map((s, i) => {
						const items = byStage.get(s.id) ?? [];
						const collapsed = !open.has(s.id) && items.length > COLLAPSE + 1;
						const shown = collapsed ? items.slice(0, COLLAPSE) : items;
						return (
							<div key={s.id} className={S.col}>
								<h4>
									<em>{String(i + 1).padStart(2, '0')}</em>
									{s.label}
									<small>{items.length}</small>
								</h4>
								{shown.map((n) => {
									const d = dot(n, quality);
									const imp = affected.get(n.id);
									return (
										<button
											key={n.id}
											ref={(el) => {
												if (el) refs.current.set(n.id, el);
												else refs.current.delete(n.id);
											}}
											className={[
												S.node,
												S['k_' + n.stage] ?? '',
												match(n) ? '' : S.dim,
												n.id === selected ? S.sel : '',
												imp
													? imp === 'confirmed'
														? S.impact
														: S.impactWeak
													: '',
												focus.has(n.id) ? S.focus : '',
												replayAt != null && n.ref === replayAt
													? S.replayOn
													: '',
												n.evidence_state === 'DECLARED' ? S.declared : '',
											].join(' ')}
											onClick={() => onSelect(n.id)}
											aria-label={`${KIND_LABEL[n.kind] ?? n.kind}: ${n.label}. ${EVIDENCE[n.evidence_state]}. ${d.label}`}
										>
											<span className={S.nodeTop}>
												<span className={S.nodeIcon}>
													{n.kind === 'AGENT' && n.avatar ? (
														<AgentAvatar
															look={{ kind: 'figure', id: n.avatar }}
															size={26}
														/>
													) : (
														icon(
															n.redacted
																? 'lock'
																: (KIND_ICON[n.kind] ?? 'grid'),
															15,
														)
													)}
												</span>
												<i
													className={`${S.dot} ${S['t_' + d.tone]}`}
													title={d.label}
												>
													{d.tone === 'unknown' ? '?' : ''}
												</i>
											</span>
											<b>{n.label}</b>
											<small>{n.subtitle}</small>
											<span className={S.chips}>
												<em className={S['ev_' + n.evidence_state]}>
													{EVIDENCE[n.evidence_state] ?? n.evidence_state}
												</em>
												{n.certification_state !== 'NOT_APPLICABLE' && (
													<em className={S.cert}>
														{n.certification_state
															.replace(/_/g, ' ')
															.toLowerCase()}
													</em>
												)}
											</span>
										</button>
									);
								})}
								{items.length > COLLAPSE + 1 && (
									<button
										className={S.more}
										onClick={() =>
											setOpen(
												(o) =>
													new Set(
														o.has(s.id)
															? [...o].filter((x) => x !== s.id)
															: [...o, s.id],
													),
											)
										}
									>
										{collapsed
											? `+ ${items.length - COLLAPSE} more`
											: 'Show fewer'}
									</button>
								)}
							</div>
						);
					})}
				</div>
			</div>
			{empty && (
				<div className={S.emptyOver}>
					<State
						tone="empty"
						title={
							graph.view === 'agent'
								? 'No recorded execution evidence'
								: 'No traced dependencies yet'
						}
						text={
							graph.warnings.find(
								(w) =>
									w.code === 'NO_EVIDENCE_YET' ||
									w.code === 'TRACE_NOT_AVAILABLE',
							)?.message ?? ''
						}
					/>
				</div>
			)}
			{emptyStages.length > 0 && !empty && (
				<p className={S.hint}>No evidence in this view for: {emptyStages.join(', ')}.</p>
			)}
			<p className={S.hint}>
				{icon('help', 13)}
				Select a node to inspect its evidence, then follow its downstream impact
			</p>
		</div>
	);
}

// ----------------------------------------------------------------------------------------------- run replay

function Replay({
	runId,
	graph,
	onStep,
}: {
	runId: string | null;
	graph: FlowGraph;
	onStep: (ref: string | null) => void;
}) {
	const [ev, setEv] = useState<FlowEvents | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [i, setI] = useState(-1);
	const [playing, setPlaying] = useState(false);

	// a new run remounts this component (key), so its state starts empty; the effect only fetches
	useEffect(() => {
		if (!runId) return;
		let live = true;
		api<FlowEvents>(`/agent-runs/${encodeURIComponent(runId)}/events?limit=100`)
			.then((r) => live && setEv(r))
			.catch((e: ApiError) => live && setErr(plainError(e)));
		return () => {
			live = false;
		};
	}, [runId]);

	const events = useMemo(() => ev?.events ?? [], [ev]);
	const refOf = useCallback(
		(k: number) => {
			const e = events[k];
			return e ? (e.type === 'MODEL_INVOKED' ? (e.agent_id ?? null) : e.ref) : null;
		},
		[events],
	);
	const go = useCallback(
		(k: number) => {
			setI(k);
			onStep(refOf(k));
		},
		[onStep, refOf],
	);
	const running = playing && i < events.length - 1;
	useEffect(() => {
		if (!running) return;
		// presentation pace only: the times shown are the recorded ones
		const t = setTimeout(() => go(i + 1), 900);
		return () => clearTimeout(t);
	}, [running, i, go]);

	return (
		<section className={S.replay} aria-label="Run and verification context">
			<header>
				<div>
					<h3>Run &amp; verification context</h3>
					<p>
						Who called what, with what evidence — and what was proposed. Read-only:
						replay never re-executes anything.
					</p>
				</div>
				<button
					className={S.play}
					disabled={!runId || events.length === 0}
					onClick={() => {
						if (running) return setPlaying(false);
						go(i >= events.length - 1 ? 0 : i + 1);
						setPlaying(true);
					}}
				>
					{icon(running ? 'pause' : 'play', 15)}
					{running ? 'Pause' : 'Replay run'}
				</button>
			</header>
			{!runId && (
				<p className={S.replayEmpty}>
					Select a recorded run above to replay its events. Configured tools are not a
					run: nothing is animated without one.
				</p>
			)}
			{err && <p className={S.replayEmpty}>{err}</p>}
			{runId && ev && (
				<>
					<p className={S.replayMeta}>
						Trace <b>{ev.trace_completeness.replace('_', ' ').toLowerCase()}</b>
						{graph.trace_completeness === 'PARTIAL'
							? ' · the tool steps on the map come from the chat’s saved step list'
							: ''}
						{ev.missing ? ` · ${ev.missing}` : ''}
					</p>
					<ol className={S.events}>
						{events.map((e, k) => (
							<li
								key={`${e.type}-${e.ref}`}
								className={`${k === i ? S.evOn : ''} ${e.type.startsWith('TOOL_') && e.type !== 'TOOL_SUCCEEDED' ? S.evBad : ''}`}
							>
								<button onClick={() => (setPlaying(false), go(k))}>
									<em>{k + 1}</em>
									<b>{e.type.replace(/_/g, ' ').toLowerCase()}</b>
									<span>
										{e.agent ?? ''}
										{e.tool ? ` · ${e.tool}` : ''}
									</span>
									<small>
										{e.at
											? new Date(e.at).toLocaleTimeString('en-GB')
											: 'no time recorded'}
										{e.observed_resources && e.observed_resources.length > 0
											? ` · read ${e.observed_resources.map((r) => r.relation ?? r.ref).join(', ')}`
											: ''}
										{e.observed_resources === null &&
										e.type === 'TOOL_SUCCEEDED'
											? ' · tables not recorded'
											: ''}
									</small>
								</button>
							</li>
						))}
					</ol>
				</>
			)}
		</section>
	);
}

// ----------------------------------------------------------------------------------------------- node pop-up

function NodePopup({
	nodeId,
	graphQuery,
	fallback,
	onClose,
	onImpact,
}: {
	nodeId: string;
	graphQuery: string;
	fallback: FlowNode | null;
	onClose: () => void;
	onImpact: (id: string) => void;
}) {
	const [tab, setTab] = useState<Tab>('overview');
	const [d, setD] = useState<FlowNodeDetail | null>(null);
	const [err, setErr] = useState<string | null>(null);
	useEffect(() => {
		let live = true;
		api<FlowNodeDetail>(`/nodes/${encodeURIComponent(nodeId)}?${graphQuery}`)
			.then((r) => live && setD(r))
			.catch((e: ApiError) => live && setErr(plainError(e)));
		return () => {
			live = false;
		};
	}, [nodeId, graphQuery]);
	const n = d?.node ?? fallback;
	const title = n?.label ?? 'Node';
	return (
		<Dialog
			title={title}
			sub={
				n
					? `${(d?.stage_label ?? n.stage).toUpperCase()} · ${KIND_LABEL[n.kind] ?? n.kind}`
					: undefined
			}
			onClose={onClose}
			side
			label={`${title} details`}
		>
			<div className={S.pop}>
				<div className={S.popHead}>
					<span className={S.popIcon}>
						{n?.kind === 'AGENT' && n.avatar ? (
							<AgentAvatar look={{ kind: 'figure', id: n.avatar }} size={44} />
						) : (
							icon(n?.redacted ? 'lock' : (KIND_ICON[n?.kind ?? ''] ?? 'grid'), 24)
						)}
					</span>
					<div>
						<small>{n?.subtitle}</small>
						<div className={S.badges}>
							{n && (
								<>
									<em className={S['ev_' + n.evidence_state]}>
										{EVIDENCE[n.evidence_state]}
									</em>
									<em>
										processing{' '}
										{n.processing_status.replace(/_/g, ' ').toLowerCase()}
									</em>
									<em>
										quality {n.quality_status.replace(/_/g, ' ').toLowerCase()}
									</em>
									<em>
										certification{' '}
										{n.certification_state.replace(/_/g, ' ').toLowerCase()}
									</em>
								</>
							)}
						</div>
					</div>
				</div>
				<div className={S.popTabs} role="tablist" aria-label="Node detail">
					{TABS.map((t) => (
						<button
							key={t}
							role="tab"
							aria-selected={tab === t}
							className={tab === t ? S.popTabOn : ''}
							onClick={() => setTab(t)}
						>
							{t[0].toUpperCase() + t.slice(1)}
						</button>
					))}
				</div>
				<div className={S.popBody} role="tabpanel">
					{err && <p className={S.replayEmpty}>{err}</p>}
					{!d && !err && (
						<p className={S.replayEmpty}>Loading the node&apos;s evidence…</p>
					)}
					{d && <TabBody d={d} tab={tab} />}
				</div>
				<footer className={S.popFoot}>
					<span>
						{icon('shield', 14)}
						{n?.evidence_state === 'OBSERVED'
							? 'Recorded evidence'
							: n?.evidence_state === 'REDACTED'
								? 'Restricted: name withheld'
								: 'Configured or derived — not an observation'}
					</span>
					<button className={S.ghost} onClick={() => onImpact(nodeId)}>
						{icon('impact', 15)}
						Show impact
					</button>
					<button className={S.primary} onClick={onClose}>
						Back to map
					</button>
				</footer>
			</div>
		</Dialog>
	);
}

const show = (v: unknown): string =>
	v == null || v === '' ? '—' : typeof v === 'object' ? JSON.stringify(v) : String(v);

function Links({ title, rows }: { title: string; rows: FlowLink[] }) {
	return (
		<div className={S.linkBlock}>
			<h5>
				{title} <small>{rows.length}</small>
			</h5>
			{rows.length === 0 ? (
				<p className={S.muted}>None recorded.</p>
			) : (
				<ul className={S.links}>
					{rows.map((r) => (
						<li key={r.id}>
							<b>{r.node.label}</b>
							<span>
								{r.relation.replace(/_/g, ' ').toLowerCase()} ·{' '}
								<em className={S['c_' + r.evidence_class]}>
									{EDGE_CLASS[r.evidence_class]}
								</em>{' '}
								· {r.certainty}
							</span>
							<small>
								{r.last_observed_at
									? `observed ${when(r.last_observed_at)} · `
									: ''}
								{r.evidence_refs
									.slice(0, 3)
									.map((x) => `${x.kind} ${x.id}`)
									.join(' · ')}
								{r.missing_evidence_reason ? ` · ${r.missing_evidence_reason}` : ''}
								{r.note ? ` · ${r.note}` : ''}
							</small>
						</li>
					))}
				</ul>
			)}
		</div>
	);
}

function TabBody({ d, tab }: { d: FlowNodeDetail; tab: Tab }) {
	const t = d.tabs;
	if (tab === 'overview')
		return (
			<div className={S.cols2}>
				<div className={S.context}>
					<p className={S.ctxEyebrow}>
						{icon('spark', 13)}
						Business context
					</p>
					<h4>{d.node.label}</h4>
					{t.overview.reasons.length ? (
						<ul className={S.reasons}>
							{t.overview.reasons.map((r) => (
								<li key={r}>{r}</li>
							))}
						</ul>
					) : (
						<p className={S.muted}>No open question is recorded for this node.</p>
					)}
					<dl className={S.mini}>
						<div>
							<dt>Stage</dt>
							<dd>{d.stage_label}</dd>
						</div>
						<div>
							<dt>Evidence</dt>
							<dd>{EVIDENCE[d.node.evidence_state]}</dd>
						</div>
						<div>
							<dt>Last observed</dt>
							<dd>{when(d.node.last_observed_at)}</dd>
						</div>
					</dl>
				</div>
				<dl className={S.facts}>
					<div>
						<dt>Ownership</dt>
						<dd>
							{d.node.owner.display_name ??
								`Unassigned (${d.node.owner.unassigned_reason ?? 'not configured'})`}
						</dd>
					</div>
					{t.overview.facts.map((f) => (
						<div key={f.label}>
							<dt>
								{f.label} <small>{f.source}</small>
							</dt>
							<dd>{show(f.value)}</dd>
						</div>
					))}
				</dl>
			</div>
		);
	if (tab === 'quality')
		return t.quality.checks.length ? (
			<ul className={S.checks}>
				{t.quality.checks.map((c) => (
					<li key={c.id + c.run_id}>
						<i
							className={`${S.dot} ${S[c.result === 'PASS' ? 't_ok' : c.result === 'FAILED' ? 't_bad' : 't_unknown']}`}
						>
							{c.result === 'UNKNOWN' ? '?' : ''}
						</i>
						<div>
							<b>{c.label}</b>
							<small>
								{c.result} · run {c.run_id} · {when(c.observed_at)} ·{' '}
								{show(c.observed)}
							</small>
						</div>
					</li>
				))}
			</ul>
		) : (
			<p className={S.muted}>
				Quality: <b>{t.quality.status.replace(/_/g, ' ').toLowerCase()}</b>.{' '}
				{t.quality.note}
			</p>
		);
	if (tab === 'lineage') {
		// a prediction in production also shows its full chain, source to screen, with the exact values (owner,
		// 20 Nov 2026: the same lineage as in the model passport, here under Data operations)
		const mv = Number(d.node.resource_ref?.lineage_version_id);
		return (
			<>
				{d.node.kind === 'PREDICTION_MODEL' && Number.isFinite(mv) && mv > 0 ? (
					<section aria-label="Source to screen" style={{ marginBottom: 16 }}>
						<h4>Source to screen</h4>
						<ModelChain modelId={mv} />
					</section>
				) : null}
				<div className={S.cols2}>
					<Links title="Upstream" rows={t.lineage.upstream} />
					<Links title="Downstream" rows={t.lineage.downstream} />
				</div>
			</>
		);
	}
	if (tab === 'runs')
		return t.runs.runs.length ? (
			<table className={S.table}>
				<thead>
					<tr>
						<th>Run</th>
						<th>Status</th>
						<th>Started</th>
						<th>Details</th>
					</tr>
				</thead>
				<tbody>
					{t.runs.runs.map((r) => (
						<tr key={String(r.run_id)}>
							<td>{String(r.run_id)}</td>
							<td>{String(r.status)}</td>
							<td>{when(r.started_at as string)}</td>
							<td>
								{r.batch_id
									? `batch ${r.batch_id}`
									: Array.isArray(r.agents)
										? `${(r.agents as string[]).length} agents`
										: show(r.counts)}
							</td>
						</tr>
					))}
				</tbody>
			</table>
		) : (
			<p className={S.muted}>{t.runs.note}</p>
		);
	if (tab === 'usage')
		return (
			<div className={S.cols2}>
				<Links title="Observed use" rows={t.usage.observed} />
				<Links
					title="Configured consumers"
					rows={[...t.usage.declared, ...t.usage.derived]}
				/>
				{t.usage.unverified.length > 0 && (
					<Links title="Unknown or candidate" rows={t.usage.unverified} />
				)}
			</div>
		);
	return (
		<div className={S.cols2}>
			<dl className={S.facts}>
				<div>
					<dt>Visible to</dt>
					<dd>{t.access.visible_to}</dd>
				</div>
				<div>
					<dt>Classification</dt>
					<dd>{t.access.classification}</dd>
				</div>
				<div>
					<dt>Note</dt>
					<dd>{t.access.note}</dd>
				</div>
			</dl>
			<dl className={S.facts}>
				{t.access.rights.length === 0 && (
					<p className={S.muted}>No configured rights for this node.</p>
				)}
				{t.access.rights.map((f) => (
					<div key={f.label}>
						<dt>
							{f.label} <small>{f.source}</small>
						</dt>
						<dd>{show(f.value)}</dd>
					</div>
				))}
			</dl>
		</div>
	);
}

// ----------------------------------------------------------------------------------------------- quick help

const JOURNEY: [string, string, string][] = [
	[
		'db',
		'Source systems',
		'The organisation’s databases and ERP tables. A catalogue scan only describes them; it is not a data load.',
	],
	[
		'flow',
		'Processing',
		'Recorded pipeline runs: batch, checksum, watermark and counts. A rerun with no change is a no-op, never a new load.',
	],
	[
		'shield',
		'Data quality',
		'Deterministic checks from the run itself. A check that did not run is “not run”, never a pass.',
	],
	[
		'layers',
		'Data products',
		'A module’s contract entity as the organisation binds it. Certification is separate and needs a registry and a sign-off.',
	],
	[
		'metric',
		'Module & metrics',
		'Versioned metric definitions over the products, used by the module’s dashboards. A computed column has no single source.',
	],
	[
		'spark',
		'AI agents',
		'What an agent may use (configured) is shown apart from what a run actually called and read (observed).',
	],
];

function QuickHelp({ onClose }: { onClose: () => void }) {
	return (
		<Dialog
			title="How to read this map"
			sub="From source data to a financial decision, in six stages"
			onClose={onClose}
		>
			<div className={S.help}>
				<ol className={S.journey}>
					{JOURNEY.map(([ic, title, text], k) => (
						<li key={title}>
							<span className={S.jIcon}>{icon(ic, 18)}</span>
							<div>
								<b>
									{String(k + 1).padStart(2, '0')} · {title}
								</b>
								<p>{text}</p>
							</div>
						</li>
					))}
				</ol>
				<div className={S.helpLegend}>
					<p>
						<i className={`${S.lg} ${S.lgObserved}`} /> <b>Observed</b> — a recorded
						run, call or read.
					</p>
					<p>
						<i className={`${S.lg} ${S.lgDerived}`} /> <b>Derived</b> — from a versioned
						definition or binding.
					</p>
					<p>
						<i className={`${S.lg} ${S.lgDeclared}`} /> <b>Configured</b> — declared,
						not proof that it was used.
					</p>
					<p>
						<i className={`${S.lg} ${S.lgUnknown}`} /> <b>Unknown</b> — not enough
						evidence; never shown as confirmed.
					</p>
					<p className={S.muted}>
						Declared is not observed: a tool an agent may use is not a read, and a
						successful load is not a certified product.
					</p>
				</div>
			</div>
		</Dialog>
	);
}
