'use client';

/* Admin → Data operations (owner, 20 Nov 2026: the Data Operations Full-screen Studio package, with "real data
   plus the catalogue"; administrators only, so in Admin, not under Data). Every figure is a row the API read
   (`GET /api/data-operations`): the organisation's connections and what the catalog and the ontology hold of them, its document repositories, its pipelines and their
   runs, and each latest run's checks as the run recorded them. The connector catalogue is the package's: an entry the
   platform connects today opens a real connection form (test, then save, through `/api/connections`); every other
   entry says what its adapter will need and that it is not built. Nothing is simulated, prefilled or pretended. */

import { useQuery } from '@tanstack/react-query';
import { useRouter, useSearchParams } from 'next/navigation';
import { useMemo, useState } from 'react';
import { connectionService } from '@core/services/connections';
import { plainError } from '@lib/failText';
import { Dialog } from '@components/fpa/ui';
import { DotOrText } from '@components/home/DotNumber';
import { connectionFieldsFor, type ConnectionType } from '@/enums/connection';
import type { ConnectionInput } from '@/types/connection';
import { api } from '@lib/predict/api';
import { CATALOGUE, GROUPS, MARKS, NEEDS, SQL_TYPES, type CatalogueEntry } from './catalogue';
import { Close } from './Close';
import { Demo } from './Demo';
import { Incidents } from './Incidents';
import { Orchestration } from './Orchestration';
import { Studio, TREASURY } from './Studio';
import s from './dataOperations.module.css';

type Connection = {
	database: string;
	type: string | null;
	role: 'warehouse' | 'source system';
	in_catalog: boolean;
	pulled: string | null;
	schemas: number;
	tables: number;
	columns: number;
	tables_with_term: number;
	terms: number;
	terms_certified: number;
};
type Run = {
	run_id: string;
	pipeline: string;
	pipeline_version: string;
	batch_id: string | null;
	status: string;
	watermark_from: string | null;
	watermark_to: string | null;
	counts: Record<string, unknown>;
	provenance_tier: string;
	started_at: string;
	ended_at: string;
};
type Check = {
	table: string | null;
	check: string;
	ok: boolean;
	source: unknown;
	warehouse: unknown;
};
type View = {
	organisation: string;
	warehouse: string;
	connections: Connection[];
	documents: {
		repository: string;
		connector: string | null;
		synthetic: boolean;
		documents: number;
		linked: number;
	}[];
	pipelines: {
		pipeline: string;
		latest: Run;
		runs_30d: number;
		/** from the run record: data_operations.health — the rule is HEALTH_HOW */
		health: 'Healthy' | 'Warning' | 'Degraded' | 'Unknown';
		freshness: 'on time' | 'late' | 'no expectation';
		expected_every_hours: number | null;
		age_hours: number;
		due_by: string | null;
		owner: string;
		by_status_30d: Record<string, number>;
	}[];
	runs: Run[];
	quality: {
		pipeline: string;
		run_id: string;
		status: string;
		at: string;
		checks: Check[];
		error: string | null;
		passed: number;
		failed: number;
	}[];
	/** pipelines built here (New connection), run by Dagster */
	built: {
		pipeline_id: string;
		name: string;
		source_db: string;
		tables: string[];
		target_schema: string;
		schedule: string;
		published_at: string | null;
		pipeline: string;
		graph: string;
	}[];
	/** full_ui: Dagster's own UI shows every organisation — its links for platform administrators only */
	dagster: { url: string; up: boolean; full_ui?: boolean };
	/** databases on the organisation's server that can become a source */
	addable: string[];
};

const TABS = [
	['overview', 'Overview'],
	['sources', 'Sources'],
	['pipelines', 'Pipelines'],
	['quality', 'Data quality'],
	['lineage', 'Lineage'],
	['close', 'Close'],
	['incidents', 'Incidents'],
	['orchestration', 'Orchestration'],
] as const;
type Tab = (typeof TABS)[number][0];

// ----------------------------------------------------------------------------------------- plain names, never codes
const WORDS: Record<string, string> = {
	hse: 'HSE',
	scada: 'SCADA',
	gl: 'GL',
	pl: 'P&L',
	sap: 'SAP',
	erp: 'ERP',
	wms: 'WMS',
	tms: 'TMS',
	hr: 'HR',
	id: 'ID',
	usd: 'USD',
	co2e: 'CO₂e',
	mscf: 'Mscf',
	afe: 'AFE',
	fte: 'FTE',
	pct: '%',
	fx: 'FX',
	ops: 'Operations',
	kboe: 'kboe',
	mmscf: 'MMscf',
};
const human = (x: string) =>
	x
		.split('_')
		.filter(Boolean)
		.map((w, i) => WORDS[w] ?? (i === 0 ? w.charAt(0).toUpperCase() + w.slice(1) : w))
		.join(' ');
/** "corvane_erp_finance" → "ERP finance"; the warehouse is "Warehouse". */
const dbName = (db: string, warehouse: string) =>
	db === warehouse ? 'Warehouse' : human(db.split('_').slice(1).join('_') || db);
/** "feed.qarnet_trading" → "Trading · daily feed"; "reconcile.erp_finance" → "ERP finance · reconciliation". */
const pipelineName = (p: string) => {
	const [kind, rest = ''] = p.split('.', 2);
	if (kind === 'feed') return `${human(rest.split('_').slice(1).join('_') || rest)} · daily feed`;
	if (kind === 'reconcile') return `${human(rest)} · reconciliation`;
	if (kind === 'copy') return `${human(rest)} · pipeline`;
	return human(rest || kind);
};
/** lower-case the first letter of a name unless it is an acronym ("Amount USD m" → "amount USD m", "FTE" stays) */
const lowerFirst = (x: string) =>
	/^[A-Z][a-z]/.test(x) ? x.charAt(0).toLowerCase() + x.slice(1) : x;
const CHECKS: Record<string, string> = {
	source_to_warehouse_count: 'Row count',
	source_to_candidate_count: 'Rows: source = candidate',
	source_to_candidate_amount: 'Amount: source = candidate',
	no_negative_measures: 'No negative measures',
	equivalent_to_warehouse: 'Candidate = warehouse',
	unique_source_record_id: 'Unique source record IDs',
	unmapped_codes: 'No unmapped codes',
};
const checkName = (c: string) =>
	CHECKS[c] ??
	(c.startsWith('sum_')
		? `Sum of ${lowerFirst(human(c.slice(4)))}`
		: human(c.replace(/^[A-Z]+-[A-Z]+-\d+_/, '')));
const STATUS: Record<string, [string, 'ok' | 'bad' | '']> = {
	SUCCEEDED: ['Succeeded', 'ok'],
	NO_CHANGE: ['No change', ''],
	BLOCKED: ['Blocked', 'bad'],
	FAILED: ['Failed', 'bad'],
};
const PROVENANCE: Record<string, string> = {
	SYNTHETIC_MARKET_LINKED: 'Synthetic, linked to market prices',
	SYNTHETIC_GENERATED: 'Synthetic, generated',
	SOURCE_ERP_SIMULATED: 'Simulated ERP source',
	SOURCE_COPY: 'Copied from the source',
	DERIVED_VALIDATED: 'Derived and validated',
};
const when = (iso?: string | null) =>
	iso
		? new Date(iso).toLocaleString('en-GB', {
				day: 'numeric',
				month: 'short',
				hour: '2-digit',
				minute: '2-digit',
			})
		: '—';
const rowsOf = (counts: Record<string, unknown>) =>
	Object.values(counts ?? {}).reduce<number>((a, v) => a + (typeof v === 'number' ? v : 0), 0);
const shown = (v: unknown) =>
	v === null || v === undefined
		? '—'
		: typeof v === 'number'
			? v.toLocaleString('en-GB')
			: /^-?\d+(\.\d+)?$/.test(String(v))
				? Number(v).toLocaleString('en-GB', { maximumFractionDigits: 4 })
				: String(v);

const HEALTH_HOW =
	'Degraded: the latest run failed or was blocked, or a check of it failed. Warning: later than expected (its cadence plus two hours). Healthy: ran as expected and every check passed. Unknown: nothing says what to expect and no checks were recorded.';
function Health({ value }: { value: string }) {
	const tone =
		value === 'Healthy'
			? s.ok
			: value === 'Degraded'
				? s.bad
				: value === 'Warning'
					? s.warn
					: '';
	return (
		<span className={`${s.chip} ${tone}`} title={HEALTH_HOW}>
			{value}
		</span>
	);
}
const fresh = (p: {
	freshness: string;
	expected_every_hours: number | null;
	due_by: string | null;
}) =>
	p.freshness === 'no expectation'
		? 'runs when someone runs it'
		: p.freshness === 'late'
			? `late: due by ${when(p.due_by)}`
			: `on time · next by ${when(p.due_by)}`;

function Status({ value }: { value: string }) {
	const [label, tone] = STATUS[value] ?? [human(value.toLowerCase()), ''];
	return <span className={`${s.chip} ${tone ? s[tone] : ''}`}>{label}</span>;
}

function Mark({ entry }: { entry: Pick<CatalogueEntry, 'logo' | 'vendor' | 'color'> }) {
	const path = MARKS[entry.logo];
	return (
		<span className={s.mark} aria-hidden="true" style={{ color: entry.color }}>
			{path ? (
				<svg viewBox="0 0 24 24" fill="currentColor">
					<path d={path} />
				</svg>
			) : (
				// the vendor's name, set smaller the longer it is, so it fits the mark whole
				<span
					style={{
						fontSize: `${Math.min(0.66, 4.8 / entry.vendor.split(' ')[0].length)}rem`,
					}}
				>
					{entry.vendor.split(' ')[0]}
				</span>
			)}
		</span>
	);
}

function Kpi({
	label,
	value,
	sub,
	onOpen,
}: {
	label: string;
	value: number | string;
	sub: string;
	onOpen: () => void;
}) {
	return (
		<button type="button" className={`${s.kpi} ${s.kpiBtn}`} onClick={onOpen}>
			<span className={s.kpiLabel}>{label}</span>
			<span className={s.kpiValue}>
				<DotOrText value={value} size={26} />
			</span>
			<span className={s.kpiSub}>{sub}</span>
		</button>
	);
}

type KpiKey = 'connections' | 'tables' | 'terms' | 'documents' | 'runs' | 'checks';

/** What a KPI counts, how, and the rows it is the total of (owner, 20 Nov 2026: "press the KPIs and see what the
 *  numbers mean"). Opens in the middle, as every card does. */
function KpiDetail({ k, v, close }: { k: KpiKey; v: View; close: () => void }) {
	const db = (c: Connection) => dbName(c.database, v.warehouse);
	const spec: Record<
		KpiKey,
		{ title: string; what: string; how: string; head: string[]; rows: (string | number)[][] }
	> = {
		connections: {
			title: 'Connections',
			what: `The databases registered as connections of ${v.organisation}: the warehouse, which the dashboards and chat read, and the source systems its data comes from.`,
			how: 'One per registered database of the organisation; the warehouse counts even when it is not registered separately.',
			head: ['Source', 'Role', 'Type', 'Catalog read'],
			rows: v.connections.map((c) => [
				db(c),
				c.role,
				c.type ?? '—',
				c.in_catalog ? when(c.pulled) : 'not in the catalog',
			]),
		},
		tables: {
			title: 'Tables in the catalog',
			what: 'The tables and columns the catalog read from those databases: their structure (metadata), not their rows.',
			how: 'The sum of the tables (and columns) per database.',
			head: ['Source', 'Schemas', 'Tables', 'Columns'],
			rows: v.connections.map((c) => [db(c), c.schemas, c.tables, c.columns]),
		},
		terms: {
			title: 'Certified terms',
			what: "A term is the ontology's business name and meaning for a table. Certified means a person confirmed it; until then the name is the one the semantic compilation chose.",
			how: 'Certified terms out of all terms of the tables of these databases.',
			head: ['Source', 'Tables', 'With a term', 'Terms', 'Certified'],
			rows: v.connections.map((c) => [
				db(c),
				c.tables,
				c.tables_with_term,
				c.terms,
				c.terms_certified,
			]),
		},
		documents: {
			title: 'Documents',
			what: "The files in the organisation's document repositories. Linked: a row in the warehouse cites the document, which links it to that row's term.",
			how: 'The sum of the documents per repository; linked counts the documents at least one row cites.',
			head: ['Repository', 'Documents', 'Linked', 'Data'],
			rows: v.documents.map((d) => [
				d.repository,
				d.documents,
				d.linked,
				d.synthetic ? 'synthetic' : 'real',
			]),
		},
		runs: {
			title: 'Pipeline runs',
			what: 'Every recorded run of a pipeline in the last 30 days. Failed: the run stopped with an error. Blocked: a check failed and the load was rolled back, so nothing half-loaded stays.',
			how: 'every run in the append-only run record (data_pipeline_run), per pipeline and status.',
			head: ['Pipeline', 'Runs', 'Succeeded', 'No change', 'Failed', 'Blocked'],
			rows: v.pipelines.map((p) => [
				pipelineName(p.pipeline),
				p.runs_30d,
				p.by_status_30d.SUCCEEDED ?? 0,
				p.by_status_30d.NO_CHANGE ?? 0,
				p.by_status_30d.FAILED ?? 0,
				p.by_status_30d.BLOCKED ?? 0,
			]),
		},
		checks: {
			title: 'Checks passed',
			what: "The checks of each pipeline's latest run: for example, the row count and the sum of every numeric column must be the same in the source and in the warehouse.",
			how: 'Passed checks out of all checks recorded by the latest run of each pipeline; Data quality shows every check with its figures.',
			head: ['Pipeline', 'Latest run', 'Passed', 'Failed'],
			rows: v.quality.map((q) => [pipelineName(q.pipeline), when(q.at), q.passed, q.failed]),
		},
	};
	const d = spec[k];
	return (
		<Dialog side title={d.title} sub={v.organisation} onClose={close}>
			<div className={s.detail}>
				<p className={s.p}>{d.what}</p>
				<p className={s.cardSub}>How it is counted: {d.how}</p>
				{d.rows.length ? (
					<div className={s.tableWrap}>
						<table className={s.table}>
							<thead>
								<tr>
									{d.head.map((h, i) => (
										<th key={h} className={i ? s.num : undefined}>
											{h}
										</th>
									))}
								</tr>
							</thead>
							<tbody>
								{d.rows.map((r, i) => (
									<tr key={i}>
										{r.map((c, j) => (
											<td
												key={j}
												className={
													j && typeof c === 'number' ? s.num : undefined
												}
											>
												{typeof c === 'number'
													? c.toLocaleString('en-GB')
													: c}
											</td>
										))}
									</tr>
								))}
							</tbody>
						</table>
					</div>
				) : (
					<p className={s.empty}>Nothing recorded yet.</p>
				)}
			</div>
		</Dialog>
	);
}

// ----------------------------------------------------------------------------------------------------- the screens
function Overview({
	v,
	go,
	start,
}: {
	v: View;
	go: (t: Tab) => void;
	start: (query: string) => void;
}) {
	const [open, setOpen] = useState<KpiKey | null>(null);
	const sources = v.connections.filter((c) => c.role === 'source system');
	const tables = v.connections.reduce((a, c) => a + c.tables, 0);
	const columns = v.connections.reduce((a, c) => a + c.columns, 0);
	const terms = v.connections.reduce((a, c) => a + c.terms, 0);
	const certified = v.connections.reduce((a, c) => a + c.terms_certified, 0);
	const docs = v.documents.reduce((a, d) => a + d.documents, 0);
	const linked = v.documents.reduce((a, d) => a + d.linked, 0);
	const runs30 = v.pipelines.reduce((a, p) => a + p.runs_30d, 0);
	const bad30 = v.pipelines.reduce(
		(a, p) => a + (p.by_status_30d.FAILED ?? 0) + (p.by_status_30d.BLOCKED ?? 0),
		0,
	);
	const passed = v.quality.reduce((a, q) => a + q.passed, 0);
	const checks = v.quality.reduce((a, q) => a + q.passed + q.failed, 0);
	return (
		<>
			<section className={s.kpis} aria-label="Data operations in figures">
				<Kpi
					onOpen={() => setOpen('connections')}
					label="Connections"
					value={v.connections.length}
					sub={`the warehouse and ${sources.length} source systems`}
				/>
				<Kpi
					onOpen={() => setOpen('tables')}
					label="Tables in the catalog"
					value={tables}
					sub={`${columns.toLocaleString('en-GB')} columns`}
				/>
				<Kpi
					onOpen={() => setOpen('terms')}
					label="Certified terms"
					value={certified}
					sub={`of ${terms} terms`}
				/>
				<Kpi
					onOpen={() => setOpen('documents')}
					label="Documents"
					value={docs}
					sub={`${linked} linked to the ontology`}
				/>
				<Kpi
					onOpen={() => setOpen('runs')}
					label="Pipeline runs"
					value={runs30}
					sub={`last 30 days · ${bad30} failed or blocked`}
				/>
				<Kpi
					onOpen={() => setOpen('checks')}
					label="Checks passed"
					value={passed}
					sub={`of ${checks} in the latest runs`}
				/>
			</section>
			{open && <KpiDetail k={open} v={v} close={() => setOpen(null)} />}
			<div className={s.grid}>
				<section className={s.card}>
					<div className={s.cardHead}>
						<h2 className={s.cardTitle}>Connections</h2>
						<button type="button" className={s.link} onClick={() => go('sources')}>
							Sources
						</button>
					</div>
					<div className={s.list}>
						{v.connections.map((c) => (
							<div key={c.database} className={s.row}>
								<div className={s.rowMain}>
									<span className={s.rowTitle}>
										{dbName(c.database, v.warehouse)}
									</span>
									<span className={s.rowSub}>
										{c.tables} tables · {c.terms_certified} of {c.terms} terms
										certified
									</span>
								</div>
								<span className={s.rowEnd}>{c.type ?? '—'}</span>
							</div>
						))}
					</div>
				</section>
				<section className={s.card}>
					<div className={s.cardHead}>
						<h2 className={s.cardTitle}>Pipelines</h2>
						<button type="button" className={s.link} onClick={() => go('pipelines')}>
							Runs
						</button>
					</div>
					{v.pipelines.length ? (
						<div className={s.list}>
							{v.pipelines.map((p) => (
								<div key={p.pipeline} className={s.row}>
									<div className={s.rowMain}>
										<span className={s.rowTitle}>
											{pipelineName(p.pipeline)}
										</span>
										<span className={s.rowSub}>
											{when(p.latest.started_at)} · {fresh(p)}
										</span>
									</div>
									<Health value={p.health} />
								</div>
							))}
						</div>
					) : (
						<p className={s.empty}>
							No pipeline has recorded a run for {v.organisation} yet.
						</p>
					)}
				</section>
				<section className={s.card}>
					<div className={s.cardHead}>
						<h2 className={s.cardTitle}>Data quality</h2>
						<button type="button" className={s.link} onClick={() => go('quality')}>
							Checks
						</button>
					</div>
					{v.quality.length ? (
						<div className={s.list}>
							{v.quality.map((q) => (
								<div key={q.pipeline} className={s.row}>
									<div className={s.rowMain}>
										<span className={s.rowTitle}>
											{pipelineName(q.pipeline)}
										</span>
										<span className={s.rowSub}>
											{q.error
												? 'the run stopped before its checks'
												: q.passed + q.failed
													? `${q.passed} of ${q.passed + q.failed} checks passed`
													: 'no checks recorded in this run'}
										</span>
									</div>
									<span
										className={`${s.chip} ${q.failed || q.error ? s.bad : s.ok}`}
									>
										{q.failed || q.error ? 'Attention' : 'Passed'}
									</span>
								</div>
							))}
						</div>
					) : (
						<p className={s.empty}>
							No checks recorded yet: checks are written by a pipeline run.
						</p>
					)}
				</section>
				<section className={`${s.card} ${s.span3}`}>
					<div className={s.cardHead}>
						<h2 className={s.cardTitle}>Tutorials</h2>
						<p className={s.cardSub}>
							Step by step through the nine steps of a new connection
						</p>
					</div>
					<div className={s.tutorials}>
						{/* the real tutorial is the organisation's own: shown where its treasury database was set up for it */}
						{(v.addable.includes(TREASURY.db) ||
							v.connections.some((c) => c.database === TREASURY.db)) && (
							<button
								type="button"
								className={s.entry}
								disabled={!v.addable.includes(TREASURY.db)}
								onClick={() =>
									start(`flow=new&tour=treasury&step=0&db=${TREASURY.db}`)
								}
							>
								<span className={s.rowMain}>
									<span className={s.entryName}>
										Connect Corvane&rsquo;s treasury system
									</span>
									<span className={s.entrySub}>
										Real: PostgreSQL → warehouse, run by Dagster, published to
										the ontology
									</span>
									<span className={s.entrySub}>
										{v.addable.includes(TREASURY.db)
											? '9 steps'
											: 'Done: the treasury system is already a source'}
									</span>
								</span>
							</button>
						)}
						{(['sap', 'databricks'] as const).map((k) => (
							<button
								key={k}
								type="button"
								className={s.entry}
								onClick={() => start(`flow=new&tour=${k}`)}
							>
								<Mark
									entry={{
										logo: k,
										vendor: k === 'sap' ? 'SAP' : 'Databricks',
										color: k === 'sap' ? '#0b89d7' : '#ff3621',
									}}
								/>
								<span className={s.rowMain}>
									<span className={s.entryName}>
										{k === 'sap'
											? 'SAP S/4HANA Cloud'
											: 'Databricks SQL Warehouse'}
									</span>
									<span className={s.entrySub}>
										{k === 'sap'
											? 'Journal entries → finance actuals'
											: 'Refinery data → operations product'}
									</span>
									<span className={s.entrySub}>
										Simulated: nothing is connected · 9 steps
									</span>
								</span>
							</button>
						))}
					</div>
				</section>
			</div>
		</>
	);
}

function Sources({ v, open }: { v: View; open: (id: string) => void }) {
	const [group, setGroup] = useState('All');
	const [q, setQ] = useState('');
	const list = useMemo(
		() =>
			CATALOGUE.filter(
				(c) =>
					(group === 'All' || c.group === group) &&
					`${c.name} ${c.vendor} ${c.desc}`.toLowerCase().includes(q.toLowerCase()),
			),
		[group, q],
	);
	return (
		<div className={s.grid}>
			<section className={`${s.card} ${s.span2}`}>
				<div className={s.cardHead}>
					<h2 className={s.cardTitle}>Connected</h2>
					<p className={s.cardSub}>
						{v.connections.length} databases of {v.organisation}
					</p>
				</div>
				<div className={s.tableWrap}>
					<table className={s.table}>
						<thead>
							<tr>
								<th>Source</th>
								<th>Type</th>
								<th className={s.num}>Schemas</th>
								<th className={s.num}>Tables</th>
								<th className={s.num}>Columns</th>
								<th>Catalog read</th>
							</tr>
						</thead>
						<tbody>
							{v.connections.map((c) => (
								<tr key={c.database}>
									<td>
										{dbName(c.database, v.warehouse)}
										<div className={s.muted}>{c.role}</div>
									</td>
									<td>{c.type ?? '—'}</td>
									<td className={s.num}>{c.schemas}</td>
									<td className={s.num}>{c.tables}</td>
									<td className={s.num}>{c.columns.toLocaleString('en-GB')}</td>
									<td>{c.in_catalog ? when(c.pulled) : 'not in the catalog'}</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			</section>
			<section className={s.card}>
				<div className={s.cardHead}>
					<h2 className={s.cardTitle}>Document repositories</h2>
				</div>
				{v.documents.length ? (
					<div className={s.list}>
						{v.documents.map((d) => (
							<div key={d.repository} className={s.row}>
								<div className={s.rowMain}>
									<span className={s.rowTitle}>{d.repository}</span>
									<span className={s.rowSub}>
										{d.documents} documents · {d.linked} linked to the ontology
										{d.synthetic ? ' · synthetic' : ''}
									</span>
								</div>
							</div>
						))}
					</div>
				) : (
					<p className={s.empty}>No document repository yet.</p>
				)}
			</section>
			<section className={`${s.card} ${s.span3}`}>
				<div className={s.cardHead}>
					<h2 className={s.cardTitle}>Add a source</h2>
					<p className={s.cardSub}>
						{CATALOGUE.length} connector variants ·{' '}
						{CATALOGUE.filter((c) => SQL_TYPES[c.id]).length} available now
					</p>
				</div>
				<div className={s.filters} role="group" aria-label="Connector group">
					{GROUPS.map((g) => (
						<button
							key={g}
							type="button"
							aria-pressed={group === g}
							className={`${s.pill} ${group === g ? s.pillOn : ''}`}
							onClick={() => setGroup(g)}
						>
							{g}
						</button>
					))}
					<input
						className={s.search}
						type="search"
						value={q}
						onChange={(e) => setQ(e.target.value)}
						placeholder="Search connectors"
						aria-label="Search connectors"
					/>
				</div>
				<div className={s.cat}>
					{list.map((c) => (
						<button
							key={c.id}
							type="button"
							className={s.entry}
							onClick={() => open(c.id)}
						>
							<Mark entry={c} />
							<span className={s.rowMain}>
								<span className={s.entryName}>{c.name}</span>
								<span className={s.entrySub}>{c.mode}</span>
								<span className={s.entrySub}>
									{SQL_TYPES[c.id] ? 'Available' : availability(c.availability)}
								</span>
							</span>
						</button>
					))}
					{!list.length && <p className={s.empty}>No connector matches.</p>}
				</div>
			</section>
		</div>
	);
}
const availability = (a: string) =>
	a === 'Design adapter' || a === 'Existing SQL connector' ? 'Adapter to be built' : a;

function Setup({
	id,
	back,
	onConnected,
}: {
	id: string;
	back: () => void;
	/** the saved connection joins the organisation; the New connection flow goes on at Discover */
	onConnected: (database: string) => void;
}) {
	const c = CATALOGUE.find((x) => x.id === id);
	const type: ConnectionType | undefined = c ? SQL_TYPES[c.id] : undefined;
	const [values, setValues] = useState<Record<string, string>>({});
	const [busy, setBusy] = useState(false);
	const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
	const [tested, setTested] = useState(false);
	if (!c) return <p className={s.empty}>No such connector.</p>;
	const fields = type ? connectionFieldsFor(type).filter((f) => !f.testOnly) : [];
	const input = (): ConnectionInput =>
		({
			type,
			...Object.fromEntries(
				fields.map((f) => [
					f.key,
					f.boolean ? values[f.key] === 'true' : (values[f.key] ?? '').trim(),
				]),
			),
		}) as ConnectionInput;
	const complete = fields.every((f) => f.optional || (values[f.key] ?? '').trim());
	const run = async (save: boolean) => {
		setBusy(true);
		setMsg(null);
		let tested: string[] = [];
		try {
			if (save) await connectionService.create(input());
			else tested = (await connectionService.test(input())).schemas;
		} catch (failure) {
			setBusy(false);
			setMsg({ ok: false, text: plainError(failure) || 'The request failed.' });
			return;
		}
		setBusy(false);
		if (save) {
			// the connection is the platform's now; it becomes one of this organisation's sources, then Discover
			const db = (values.database ?? '').trim();
			try {
				await api('/api/data-operations/connections', {
					method: 'POST',
					body: { database: db },
				});
				onConnected(db);
			} catch (e) {
				setMsg({
					ok: false,
					text: `Connected, but not added to your organisation: ${(e as Error).message}`,
				});
			}
		} else {
			setTested(true);
			const schemas = tested;
			setMsg({
				ok: true,
				text: `The connection works${schemas.length ? `: ${schemas.length} schemas found` : ''}.`,
			});
		}
	};
	const need = NEEDS[c.id];
	return (
		<>
			<button type="button" className={s.back} onClick={back}>
				‹ Sources
			</button>
			<div className={s.setupHead}>
				<Mark entry={c} />
				<div>
					<h2 className={s.h2}>{c.name}</h2>
					<p className={s.sub}>
						{c.vendor} · {c.mode} · {type ? 'Available' : availability(c.availability)}
					</p>
				</div>
			</div>
			<div className={s.grid}>
				<section className={`${s.card} ${s.span2}`}>
					{type ? (
						<>
							<h3 className={s.cardTitle}>Connect</h3>
							<p className={s.cardSub}>
								Test the connection first; saving registers it for your
								organisation.
							</p>
							<div className={s.form}>
								{fields.map((f) =>
									f.boolean ? (
										<label key={f.key} className={`${s.field} ${s.check}`}>
											<input
												type="checkbox"
												checked={values[f.key] === 'true'}
												onChange={(e) =>
													setValues((x) => ({
														...x,
														[f.key]: e.target.checked ? 'true' : '',
													}))
												}
											/>
											{f.label}
										</label>
									) : (
										<label key={f.key} className={s.field}>
											{f.label}
											{f.optional ? ' (optional)' : ''}
											<input
												type={f.secret ? 'password' : 'text'}
												autoComplete="off"
												placeholder={f.placeholder}
												value={values[f.key] ?? ''}
												onChange={(e) => {
													setTested(false);
													setValues((x) => ({
														...x,
														[f.key]: e.target.value,
													}));
												}}
											/>
										</label>
									),
								)}
							</div>
							<div className={s.actions}>
								<button
									type="button"
									className={s.secondary}
									disabled={!complete || busy}
									onClick={() => run(false)}
								>
									Test the connection
								</button>
								<button
									type="button"
									className={s.primary}
									disabled={!tested || busy}
									onClick={() => run(true)}
								>
									Save
								</button>
							</div>
							{msg && (
								<p className={msg.ok ? s.msgOk : s.msgBad} role="status">
									{msg.text}
								</p>
							)}
						</>
					) : (
						<>
							<h3 className={s.cardTitle}>Not available yet</h3>
							<p className={s.p}>
								This adapter is not built: nothing can be connected to {c.name} from
								here yet.
							</p>
							{need && (
								<>
									<p className={s.p}>{need.intro}</p>
									<h3 className={s.cardTitle}>What it will ask for</h3>
									<ul className={s.needs}>
										{need.fields.map((f) => (
											<li key={f}>{f}</li>
										))}
									</ul>
								</>
							)}
						</>
					)}
				</section>
				<section className={s.card}>
					<h3 className={s.cardTitle}>What happens</h3>
					{type ? (
						<ul className={s.needs} style={{ columns: 1 }}>
							<li>
								The test signs in with these details and lists the schemas it can
								read.
							</li>
							<li>
								Saving stores the connection (platform administrators) and makes it
								one of your organisation&rsquo;s sources; secrets are never shown
								again. The flow goes on at Discover; a pipeline copies rows from
								PostgreSQL so far.
							</li>
							<li>
								The catalog then reads its tables and columns, and the ontology
								names them.
							</li>
							<li>No business data is copied by adding a connection.</li>
						</ul>
					) : (
						<p className={s.p}>
							{c.desc}. When the adapter is built it gets the same steps as the
							available ones: a tested connection, the catalog, the ontology, and a
							pipeline whose runs and checks show here.
						</p>
					)}
				</section>
			</div>
		</>
	);
}

function Pipelines({ v }: { v: View }) {
	const built = v.built.length ? (
		<section className={`${s.card} ${s.span3}`}>
			<div className={s.cardHead}>
				<h2 className={s.cardTitle}>Built here</h2>
				{v.dagster.full_ui ? (
					<a className={s.link} href={v.dagster.url} target="_blank" rel="noreferrer">
						Dagster {v.dagster.up ? '' : '(not reachable)'}
					</a>
				) : (
					<span className={s.cardSub}>
						run by Dagster{v.dagster.up ? '' : ' (not reachable)'}
					</span>
				)}
			</div>
			<div className={s.list}>
				{v.built.map((b) => (
					<a
						key={b.pipeline_id}
						className={s.row}
						href={`/admin/data-operations?flow=new&step=8&db=${b.source_db}&p=${b.pipeline_id}`}
					>
						<span className={s.rowMain}>
							<span className={s.rowTitle}>{b.name}</span>
							<span className={s.rowSub}>
								{dbName(b.source_db, v.warehouse)} → warehouse schema{' '}
								{b.target_schema} · {b.tables.length} tables ·{' '}
								{b.schedule === 'daily' ? 'daily' : 'on demand'} ·{' '}
								{b.published_at
									? `published ${when(b.published_at)}`
									: 'not published'}
							</span>
						</span>
						<span className={s.rowEnd}>Open</span>
					</a>
				))}
			</div>
		</section>
	) : null;
	if (!v.pipelines.length)
		return (
			<div className={s.grid}>
				{built}
				<p className={`${s.empty} ${s.span3}`}>
					No pipeline has recorded a run for {v.organisation} yet.
				</p>
			</div>
		);
	return (
		<div className={s.grid}>
			{built}
			<section className={`${s.card} ${s.span3}`}>
				<h2 className={s.cardTitle}>Pipelines</h2>
				<p className={s.cardSub}>{HEALTH_HOW}</p>
				<div className={s.tableWrap}>
					<table className={s.table}>
						<thead>
							<tr>
								<th>Pipeline</th>
								<th>Health</th>
								<th>Latest run</th>
								<th>Freshness</th>
								<th className={s.num}>Rows</th>
								<th className={s.num}>Runs, 30 days</th>
								<th>Owner</th>
								<th>Data</th>
							</tr>
						</thead>
						<tbody>
							{v.pipelines.map((p) => (
								<tr key={p.pipeline}>
									<td>{pipelineName(p.pipeline)}</td>
									<td>
										<Health value={p.health} />
									</td>
									<td>
										{when(p.latest.started_at)}
										<div className={s.muted}>
											<Status value={p.latest.status} />
										</div>
									</td>
									<td>{fresh(p)}</td>
									<td className={s.num}>
										{rowsOf(p.latest.counts).toLocaleString('en-GB')}
									</td>
									<td className={s.num}>{p.runs_30d}</td>
									<td>{p.owner}</td>
									<td>
										{PROVENANCE[p.latest.provenance_tier] ??
											human(p.latest.provenance_tier.toLowerCase())}
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			</section>
			<section className={`${s.card} ${s.span3}`}>
				<h2 className={s.cardTitle}>Run history</h2>
				<div className={s.tableWrap}>
					<table className={s.table}>
						<thead>
							<tr>
								<th>Started</th>
								<th>Pipeline</th>
								<th>Status</th>
								<th>Run</th>
								<th className={s.num}>Rows</th>
								<th className={s.num}>Duration</th>
							</tr>
						</thead>
						<tbody>
							{v.runs.map((r) => (
								<tr key={r.run_id}>
									<td>{when(r.started_at)}</td>
									<td>{pipelineName(r.pipeline)}</td>
									<td>
										<Status value={r.status} />
									</td>
									<td>
										{r.batch_id &&
										/^[0-9a-f-]{36}$/.test(r.batch_id) &&
										!v.dagster.full_ui ? (
											'Dagster'
										) : r.batch_id && /^[0-9a-f-]{36}$/.test(r.batch_id) ? (
											<a
												className={s.link}
												href={`${v.dagster.url}/runs/${r.batch_id}`}
												target="_blank"
												rel="noreferrer"
											>
												Dagster run
											</a>
										) : (
											<span className={s.muted}>
												{r.pipeline.startsWith('feed.')
													? 'daily feed job'
													: 'host job'}
											</span>
										)}
									</td>
									<td className={s.num}>
										{rowsOf(r.counts).toLocaleString('en-GB')}
									</td>
									<td className={s.num}>
										{Math.max(
											0,
											Math.round(
												(Date.parse(r.ended_at) -
													Date.parse(r.started_at)) /
													1000,
											),
										)}{' '}
										s
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			</section>
		</div>
	);
}

function Quality({ v }: { v: View }) {
	if (!v.quality.length)
		return (
			<p className={s.empty}>No checks recorded yet: checks are written by a pipeline run.</p>
		);
	return (
		<div className={s.grid2}>
			{v.quality.map((q) => (
				<section key={q.pipeline} className={s.card}>
					<div className={s.cardHead}>
						<h2 className={s.cardTitle}>{pipelineName(q.pipeline)}</h2>
						<Status value={q.status} />
					</div>
					<p className={s.cardSub}>
						Latest run {when(q.at)} ·{' '}
						{q.passed + q.failed
							? `${q.passed} of ${q.passed + q.failed} checks passed`
							: 'no checks recorded'}
					</p>
					{q.error && <p className={s.msgBad}>{q.error.split('\n')[0]}</p>}
					{q.checks.length > 0 && (
						<div className={s.tableWrap}>
							<table className={s.table}>
								<thead>
									<tr>
										<th>Check</th>
										<th className={s.num}>Source</th>
										<th className={s.num}>Warehouse</th>
										<th />
									</tr>
								</thead>
								<tbody>
									{q.checks.map((c, i) => (
										<tr key={`${c.table}-${c.check}-${i}`}>
											<td>
												{checkName(c.check)}
												{c.table && (
													<div className={s.muted}>{c.table}</div>
												)}
											</td>
											<td className={s.num}>{shown(c.source)}</td>
											<td className={s.num}>{shown(c.warehouse)}</td>
											<td>
												<span
													className={`${s.chip} ${c.ok ? s.ok : s.bad}`}
												>
													{c.ok ? 'Pass' : 'Fail'}
												</span>
											</td>
										</tr>
									))}
								</tbody>
							</table>
						</div>
					)}
				</section>
			))}
		</div>
	);
}

function Lineage({ v }: { v: View }) {
	const suffix = (db: string) => db.split('_').slice(1).join('_');
	const pipesOf = (db: string) =>
		v.pipelines.filter(
			(p) => p.pipeline === `feed.${db}` || p.pipeline === `reconcile.${suffix(db)}`,
		);
	return (
		<div className={s.grid}>
			<section className={`${s.card} ${s.span3}`}>
				<div className={s.cardHead}>
					<h2 className={s.cardTitle}>From source to ontology</h2>
					<a className={s.link} href="/admin/data-flow">
						Data &amp; AI Flow Explorer
					</a>
				</div>
				<p className={s.cardSub}>
					Each source: what the catalog read, what the ontology made of it, and the
					pipeline that brings it into the warehouse.
				</p>
				<div className={s.tableWrap}>
					<table className={s.table}>
						<thead>
							<tr>
								<th>Source</th>
								<th>Catalog</th>
								<th>Ontology</th>
								<th>Pipeline</th>
								<th>Into</th>
							</tr>
						</thead>
						<tbody>
							{v.connections.map((c) => {
								const pipes = pipesOf(c.database);
								return (
									<tr key={c.database}>
										<td>
											{dbName(c.database, v.warehouse)}
											<div className={s.muted}>{c.type ?? '—'}</div>
										</td>
										<td>
											{c.tables} tables · {c.columns.toLocaleString('en-GB')}{' '}
											columns
										</td>
										<td>
											{c.tables_with_term} of {c.tables} tables with a term ·{' '}
											{c.terms_certified} certified
										</td>
										<td>
											{c.role === 'warehouse'
												? '—'
												: pipes.length
													? pipes.map((p) => (
															<div key={p.pipeline}>
																{pipelineName(p.pipeline)}{' '}
																<Status value={p.latest.status} />
															</div>
														))
													: 'no recorded runs'}
										</td>
										<td>
											{c.role === 'warehouse'
												? 'Dashboards and chat'
												: pipes.length
													? 'Warehouse'
													: '—'}
										</td>
									</tr>
								);
							})}
							{v.documents.map((d) => (
								<tr key={d.repository}>
									<td>
										{d.repository}
										<div className={s.muted}>documents</div>
									</td>
									<td>{d.documents} documents</td>
									<td>{d.linked} linked to a term</td>
									<td>—</td>
									<td>Document store</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			</section>
		</div>
	);
}

export function DataOperations() {
	const router = useRouter();
	const params = useSearchParams();
	const tab = (TABS.find(([k]) => k === params.get('tab'))?.[0] ?? 'overview') as Tab;
	const connector = params.get('connector');
	const flow = params.get('flow');
	const tour = params.get('tour');
	const q = useQuery({
		queryKey: ['data-operations'],
		queryFn: () => api<View>('/api/data-operations'),
		staleTime: 30_000,
	});
	const go = (t: Tab, extra = '') =>
		router.push(`/admin/data-operations?tab=${t}${extra}`, { scroll: false });
	// the warehouse first, then the source systems by name
	const v = q.data && {
		...q.data,
		connections: [...q.data.connections].sort(
			(a, b) =>
				Number(b.role === 'warehouse') - Number(a.role === 'warehouse') ||
				dbName(a.database, q.data!.warehouse).localeCompare(
					dbName(b.database, q.data!.warehouse),
				),
		),
	};
	return (
		<div className={s.page}>
			<div className={s.inner}>
				<div className={s.top}>
					<div>
						<h1 className={s.h1}>Data operations</h1>
						<p className={s.sub}>
							{v
								? `${v.organisation} · connections, pipelines and checks as recorded`
								: ' '}
						</p>
					</div>
					<div className={s.topRight}>
						<nav className={s.tabs} aria-label="Data operations">
							{TABS.map(([k, label]) => (
								<button
									key={k}
									type="button"
									className={`${s.tab} ${tab === k && !connector && !flow ? s.tabOn : ''}`}
									aria-current={
										tab === k && !connector && !flow ? 'page' : undefined
									}
									onClick={() => go(k)}
								>
									{tab === k && !connector && !flow && (
										<span className={s.tabDot} aria-hidden="true" />
									)}
									{label}
								</button>
							))}
						</nav>
						<button
							type="button"
							className={s.primary}
							onClick={() =>
								router.push('/admin/data-operations?flow=new&step=0', {
									scroll: false,
								})
							}
						>
							+ New connection
						</button>
					</div>
				</div>
				{q.isError && <p className={s.msgBad}>{(q.error as Error).message}</p>}
				{!v && !q.isError && <p className={s.empty}>Reading the data operations…</p>}
				{v &&
					(flow ? (
						tour === 'sap' || tour === 'databricks' ? (
							<Demo kind={tour} exit={() => go('overview')} />
						) : (
							<Studio
								addable={v.addable}
								organisation={v.organisation}
								dagsterUp={v.dagster.up}
								exit={() => go('overview')}
							/>
						)
					) : connector ? (
						<Setup
							id={connector}
							back={() => go('sources')}
							onConnected={(db) =>
								router.push(
									`/admin/data-operations?flow=new&step=2&db=${encodeURIComponent(db)}`,
									{ scroll: false },
								)
							}
						/>
					) : tab === 'overview' ? (
						<Overview
							v={v}
							go={go}
							start={(query) =>
								router.push(`/admin/data-operations?${query}`, { scroll: false })
							}
						/>
					) : tab === 'sources' ? (
						<Sources
							v={v}
							open={(id) => go('sources', `&connector=${encodeURIComponent(id)}`)}
						/>
					) : tab === 'pipelines' ? (
						<Pipelines v={v} />
					) : tab === 'quality' ? (
						<Quality v={v} />
					) : tab === 'orchestration' ? (
						<Orchestration />
					) : tab === 'close' ? (
						<Close />
					) : tab === 'incidents' ? (
						<Incidents />
					) : (
						<Lineage v={v} />
					))}
			</div>
		</div>
	);
}
