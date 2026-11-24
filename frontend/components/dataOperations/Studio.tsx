'use client';

/* New connection, end to end (owner, 20 Nov 2026: "a separate button on the main screen to make the connector … I want
   to really go through it end to end, and the tutorials"). Nine steps on one page, never a drawer: Choose → Connect →
   Discover → Pipeline → Mapping → Quality → Publish → Lineage → Monitor. Every step is real: the connection is
   registered and catalogued, the pipeline is defined and Dagster runs it, its checks roll back a bad load, publishing
   asks the catalog and the semantic layer to read the new tables. The step, the database, the tables and the pipeline
   live in the URL, so the flow survives a reload. In the guided tutorial (`tour=treasury`) a guide card leads and the
   flow's own stepper is hidden (one progress indicator, as the package asks). */

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter, useSearchParams } from 'next/navigation';
import { useEffect, useMemo, useState } from 'react';
import { Dialog } from '@/components/fpa/ui';
import { api } from '@/lib/predict/api';
import { CATALOGUE, MARKS, SQL_TYPES } from './catalogue';
import s from './dataOperations.module.css';

export const STEPS = [
	'Choose',
	'Connect',
	'Discover',
	'Pipeline',
	'Mapping',
	'Quality',
	'Publish',
	'Lineage',
	'Monitor',
] as const;

/** The real tutorial: Corvane's treasury system, a fictional database on its own server (dev_tools/gen_corvane_treasury.py). */
export const TREASURY = {
	db: 'corvane_treasury',
	name: 'Treasury to warehouse',
	schema: 'treasury',
	guide: [
		'Pick the source. Corvane’s treasury system is a database the platform team set up on its server, not one of its sources yet.',
		'Connect it. The connection uses the warehouse’s server and login, so no password goes through the browser. The catalog starts reading it at once.',
		'See what it holds: bank accounts, daily balances and FX deals, with their columns and row counts. Keep all three tables.',
		'Define the pipeline into the warehouse schema \u201ctreasury\u201d. The accounts load in full; the daily balances and the deals load incrementally by their dates, three days back for late corrections. Dagster loads it as assets and a job the moment you create it.',
		'Every column lands under the same name and type. Numeric columns are checked by their sum, key columns must not be empty.',
		'Run it in Dagster. The checks run before the load commits; one failed check rolls the whole load back.',
		'Publish: the catalog reads the warehouse again and the semantic layer gives the new tables their terms.',
		'Follow each table from the source to its term in the ontology.',
		'The pipeline’s runs, and its asset graph in Dagster. Run it again any time; every run is recorded.',
	],
};

type Column = {
	name: string;
	type: string;
	numeric: boolean;
	pk: boolean;
	/** what it can be as an incremental cursor */
	cursor: 'date' | 'timestamp' | 'integer' | null;
};
type Mode = { mode: 'full' | 'incremental'; cursor?: string; lookback?: number };
type Discover = {
	database: string;
	in_catalog: boolean;
	catalog_tables: number;
	pulled: string | null;
	tables: { table: string; rows: number; columns: Column[] }[];
};
type Check = {
	table: string | null;
	check: string;
	ok: boolean;
	source: unknown;
	warehouse: unknown;
};
type PipelineRun = {
	run_id: string;
	batch_id: string;
	status: string;
	counts: Record<string, number>;
	checks: Check[];
	error: string | null;
	load: Record<
		string,
		{ mode: string; rows_loaded: number; since?: string; lookback?: number }
	> | null;
	started_at: string;
	ended_at: string;
	dagster_url: string;
};
type Pipeline = {
	pipeline_id: string;
	name: string;
	source_db: string;
	tables: string[];
	target_schema: string;
	schedule: string;
	published_at: string | null;
	job: string;
	graph: string;
	mapping: {
		source: string;
		target: string;
		type: string;
		key: boolean;
		checked: string | null;
	}[];
	runs: PipelineRun[];
	warehouse_terms: { table: string; term: string | null; certified: boolean }[];
	warehouse_pulled: string | null;
	/** the semantic compilation (it compiles every database in turn) */
	compile: { running: boolean | null; last_success_at?: string | null };
	/** Dagster's own UI shows every organisation: its links for platform administrators only */
	full_ui: boolean;
	tables_state: {
		table: string;
		mode: 'full' | 'incremental';
		cursor?: string;
		lookback?: number;
		watermark: string | null;
		loaded_at: string | null;
	}[];
	schema_blocks: string[];
	schema_diff: Record<
		string,
		{ added: string[]; removed: string[]; retyped: string[]; key_changed: boolean }
	>;
	schema_policy: 'block' | 'add_columns';
	events: { at: string; by: string; action: string; detail: string | null }[];
	dagster_error?: string | null;
};
type DagsterRun = { runId: string; status: string; url: string };

const when = (iso?: string | null) =>
	iso
		? new Date(iso).toLocaleString('en-GB', {
				day: 'numeric',
				month: 'short',
				hour: '2-digit',
				minute: '2-digit',
			})
		: '—';
const human = (x: string) => x.replace(/^[^_]+_/, '').replace(/_/g, ' ');
const shown = (v: unknown) =>
	v === null || v === undefined
		? '—'
		: /^-?\d+(\.\d+)?$/.test(String(v))
			? Number(v).toLocaleString('en-GB', { maximumFractionDigits: 4 })
			: String(v);
const checkName = (c: string) =>
	c === 'source_to_warehouse_count'
		? 'Row count'
		: c === 'no_null_key'
			? 'Key never empty'
			: c.startsWith('sum_')
				? `Sum of ${c.slice(4).replace(/_/g, ' ')}`
				: c.replace(/_/g, ' ');
const STATUS: Record<string, [string, string]> = {
	SUCCEEDED: ['Succeeded', 'ok'],
	SUCCESS: ['Succeeded', 'ok'],
	BLOCKED: ['Blocked', 'bad'],
	FAILED: ['Failed', 'bad'],
	FAILURE: ['Failed', 'bad'],
	QUEUED: ['Queued', ''],
	STARTING: ['Starting', ''],
	STARTED: ['Running', ''],
	CANCELED: ['Cancelled', 'bad'],
};
function Status({ value }: { value: string }) {
	const [label, tone] = STATUS[value] ?? [value.toLowerCase(), ''];
	return <span className={`${s.chip} ${tone ? s[tone] : ''}`}>{label}</span>;
}

export function Studio({
	addable,
	organisation,
	dagsterUp,
	exit,
}: {
	addable: string[];
	organisation: string;
	dagsterUp: boolean;
	exit: () => void;
}) {
	const router = useRouter();
	const params = useSearchParams();
	const qc = useQueryClient();
	const tour = params.get('tour') === 'treasury';
	const step = Math.min(Math.max(Number(params.get('step') ?? 0), 0), STEPS.length - 1);
	const db = params.get('db') ?? (tour ? TREASURY.db : '');
	const pid = params.get('p') ?? '';
	const picked = useMemo(() => (params.get('t') ?? '').split(',').filter(Boolean), [params]);
	const set = (patch: Record<string, string | number | null>) => {
		const q = new URLSearchParams(params.toString());
		for (const [k, v] of Object.entries(patch)) {
			if (v === null || v === '') q.delete(k);
			else q.set(k, String(v));
		}
		router.push(`/admin/data-operations?${q.toString()}`, { scroll: false });
	};
	const go = (n: number) => set({ step: n });
	const [busy, setBusy] = useState(false);
	const [err, setErr] = useState<string | null>(null);
	const call = async (f: () => Promise<void>) => {
		setBusy(true);
		setErr(null);
		try {
			await f();
		} catch (e) {
			setErr((e as Error).message);
		} finally {
			setBusy(false);
		}
	};

	const discover = useQuery({
		queryKey: ['dops-discover', db],
		queryFn: () =>
			api<Discover>(`/api/data-operations/connections/${encodeURIComponent(db)}/tables`),
		enabled: !!db && step >= 2 && step <= 3,
		refetchInterval: (q) => (q.state.data && !q.state.data.in_catalog ? 3000 : false),
		retry: false,
	});
	const pipeline = useQuery({
		queryKey: ['dops-pipeline', pid],
		queryFn: () => api<Pipeline>(`/api/data-operations/pipelines/${encodeURIComponent(pid)}`),
		enabled: !!pid && step >= 3,
	});
	const [dagRun, setDagRun] = useState<DagsterRun | null>(null);
	useEffect(() => {
		if (!dagRun || ['SUCCESS', 'FAILURE', 'CANCELED'].includes(dagRun.status)) return;
		const t = setTimeout(async () => {
			try {
				const r = await api<DagsterRun>(
					`/api/data-operations/dagster/runs/${dagRun.runId}`,
				);
				setDagRun(r);
				if (['SUCCESS', 'FAILURE', 'CANCELED'].includes(r.status)) {
					await qc.invalidateQueries({ queryKey: ['dops-pipeline', pid] });
					await qc.invalidateQueries({ queryKey: ['data-operations'] });
				}
			} catch (e) {
				setErr((e as Error).message);
			}
		}, 2000);
		return () => clearTimeout(t);
	}, [dagRun, pid, qc]);

	const p = pipeline.data;
	const last = p?.runs[0];
	const [name, setName] = useState(tour ? TREASURY.name : '');
	const [schema, setSchema] = useState(tour ? TREASURY.schema : '');
	const [schedule, setSchedule] = useState('manual');
	// the tutorial loads the daily balances and the deals incrementally, by their dates (set from the start: the flow's
	// state is rebuilt when a step changes the address)
	const [modes, setModes] = useState<Record<string, Mode>>(
		(): Record<string, Mode> =>
			tour
				? {
						'treasury.cash_balance_daily': {
							mode: 'incremental',
							cursor: 'business_date',
							lookback: 3,
						},
						'treasury.fx_deal': {
							mode: 'incremental',
							cursor: 'trade_date',
							lookback: 3,
						},
					}
				: {},
	);
	const [policy, setPolicy] = useState<'block' | 'add_columns'>('block');
	const [reasonFor, setReasonFor] = useState<{
		kind: 'resync' | 'approve';
		table?: string;
	} | null>(null);
	const [reason, setReason] = useState('');
	const [tables, setTables] = useState<string[]>(picked);
	useEffect(() => {
		// the tutorial keeps every table; otherwise start from what the URL says
		if (discover.data && !tables.length) {
			setTables(tour ? discover.data.tables.map((t) => t.table) : picked);
		}
	}, [discover.data, tables.length, tour, picked]);

	const canNext = [
		!!db,
		addable.includes(db) === false && !!db,
		tables.length > 0,
		!!pid,
		!!pid,
		last?.status === 'SUCCEEDED',
		!!p?.published_at,
		!!pid,
		false,
	][step];

	const body = (() => {
		switch (step) {
			case 0:
				return (
					<>
						<h3 className={s.cardTitle}>On your organisation&rsquo;s server</h3>
						<p className={s.cardSub}>
							Databases the platform team set up for {organisation} that are not one
							of its sources yet: they connect with the warehouse&rsquo;s server and
							login.
						</p>
						{addable.length ? (
							<div className={s.list}>
								{addable.map((d) => (
									<button
										key={d}
										type="button"
										className={`${s.row} ${s.pickRow} ${db === d ? s.picked : ''}`}
										aria-pressed={db === d}
										onClick={() => set({ db: d })}
									>
										<span className={s.rowMain}>
											<span className={s.rowTitle}>{human(d)}</span>
											<span className={s.rowSub}>{d} · PostgreSQL</span>
										</span>
										{db === d && (
											<span className={`${s.chip} ${s.ok}`}>Chosen</span>
										)}
									</button>
								))}
							</div>
						) : (
							<p className={s.empty}>
								No database is waiting for this organisation: the ones set up for it
								are already sources. Other systems connect with their own
								credentials below.
							</p>
						)}
						<h3 className={`${s.cardTitle} ${s.section}`}>Other systems</h3>
						<p className={s.cardSub}>
							{CATALOGUE.filter((c) => SQL_TYPES[c.id]).length} types connect with
							their own credentials (platform administrators); the other adapters are
							still to be built.
						</p>
						<div className={`${s.cat} ${s.catFill}`}>
							{CATALOGUE.map((c) => (
								<a
									key={c.id}
									className={s.entry}
									href={`/admin/data-operations?tab=sources&connector=${c.id}`}
								>
									<span
										className={s.mark}
										style={{ color: c.color }}
										aria-hidden="true"
									>
										{MARKS[c.logo] ? (
											<svg viewBox="0 0 24 24" fill="currentColor">
												<path d={MARKS[c.logo]} />
											</svg>
										) : (
											<span
												style={{
													fontSize: `${Math.min(0.66, 4.8 / c.vendor.split(' ')[0].length)}rem`,
												}}
											>
												{c.vendor.split(' ')[0]}
											</span>
										)}
									</span>
									<span className={s.rowMain}>
										<span className={s.entryName}>{c.name}</span>
										<span className={s.entrySub}>
											{SQL_TYPES[c.id]
												? 'Credentials form'
												: 'Adapter to be built'}
										</span>
									</span>
								</a>
							))}
						</div>
					</>
				);
			case 1:
				return (
					<>
						<h3 className={s.cardTitle}>Connect {human(db)}</h3>
						<dl className={s.facts}>
							<dt>Database</dt>
							<dd>{db}</dd>
							<dt>Server and login</dt>
							<dd>the warehouse&rsquo;s (no password in the browser)</dd>
							<dt>After connecting</dt>
							<dd>
								it becomes one of {organisation}&rsquo;s sources; the catalog reads
								its tables and columns
							</dd>
						</dl>
						{addable.includes(db) ? (
							<div className={s.actions}>
								<button
									type="button"
									className={s.primary}
									disabled={busy}
									onClick={() =>
										call(async () => {
											await api('/api/data-operations/connections', {
												method: 'POST',
												body: { database: db },
											});
											await qc.invalidateQueries({
												queryKey: ['data-operations'],
											});
											go(2);
										})
									}
								>
									{busy ? 'Connecting…' : 'Connect'}
								</button>
							</div>
						) : (
							<p className={s.msgOk}>
								Connected: {db} is one of the organisation&rsquo;s sources.
							</p>
						)}
					</>
				);
			case 2: {
				const d = discover.data;
				return (
					<>
						<h3 className={s.cardTitle}>What {human(db)} holds</h3>
						<p className={s.cardSub}>
							{!d
								? 'Reading the source…'
								: d.in_catalog
									? `The catalog has read ${d.catalog_tables} tables (${when(d.pulled)}).`
									: 'The catalog is still reading it; this updates by itself.'}
						</p>
						{discover.isError && (
							<p className={s.msgBad}>{(discover.error as Error).message}</p>
						)}
						{d && (
							<div className={s.tableWrap}>
								<table className={s.table}>
									<thead>
										<tr>
											<th />
											<th>Table</th>
											<th className={s.num}>Rows</th>
											<th className={s.num}>Columns</th>
											<th>Key</th>
										</tr>
									</thead>
									<tbody>
										{d.tables.map((t) => (
											<tr key={t.table}>
												<td>
													<input
														type="checkbox"
														aria-label={`Include ${t.table}`}
														checked={tables.includes(t.table)}
														onChange={(e) =>
															setTables((x) =>
																e.target.checked
																	? [...x, t.table]
																	: x.filter(
																			(y) => y !== t.table,
																		),
															)
														}
													/>
												</td>
												<td>{t.table}</td>
												<td className={s.num}>
													{t.rows.toLocaleString('en-GB')}
												</td>
												<td className={s.num}>{t.columns.length}</td>
												<td className={s.muted}>
													{t.columns
														.filter((c) => c.pk)
														.map((c) => c.name)
														.join(', ') || '—'}
												</td>
											</tr>
										))}
									</tbody>
								</table>
							</div>
						)}
					</>
				);
			}
			case 3:
				return p ? (
					<>
						<h3 className={s.cardTitle}>{p.name}</h3>
						<p className={s.msgOk}>
							Defined. Dagster runs it as the job {p.job}
							{p.dagster_error ? '' : '; its assets are in the graph.'}
						</p>
						{p.dagster_error && <p className={s.msgBad}>{p.dagster_error}</p>}
					</>
				) : (
					<>
						<h3 className={s.cardTitle}>Define the pipeline</h3>
						<p className={s.cardSub}>
							A full copy of {tables.length} tables from {db} into a schema of the
							warehouse; Dagster runs it.
						</p>
						<div className={s.form}>
							<label className={s.field}>
								Name
								<input value={name} onChange={(e) => setName(e.target.value)} />
							</label>
							<label className={s.field}>
								Warehouse schema
								<input
									value={schema}
									onChange={(e) => setSchema(e.target.value.toLowerCase())}
								/>
							</label>
							<label className={s.field}>
								Schedule
								<select
									className={s.select}
									value={schedule}
									onChange={(e) => setSchedule(e.target.value)}
								>
									<option value="manual">When someone runs it</option>
									<option value="daily">
										Every day at 06:30 (Dagster schedule)
									</option>
								</select>
							</label>
							<label className={s.field}>
								When the source gets new columns
								<select
									className={s.select}
									value={policy}
									onChange={(e) =>
										setPolicy(e.target.value as 'block' | 'add_columns')
									}
								>
									<option value="block">
										Stop and wait for a person to approve
									</option>
									<option value="add_columns">
										Add them to the warehouse table
									</option>
								</select>
							</label>
						</div>
						<h3 className={s.cardTitle}>How each table loads</h3>
						<p className={s.cardSub}>
							Full: the whole table every run. Incremental: only rows from the last
							loaded date (or number) less the look-back, merged on the table&rsquo;s
							key. Every run still reconciles the whole table; a removed column, a
							changed type or key always stops the run.
						</p>
						<div className={s.tableWrap}>
							<table className={s.table}>
								<thead>
									<tr>
										<th>Table</th>
										<th>Load</th>
										<th>Cursor</th>
										<th className={s.num}>Look-back</th>
									</tr>
								</thead>
								<tbody>
									{tables.map((t) => {
										const cols =
											discover.data?.tables.find((x) => x.table === t)
												?.columns ?? [];
										const keyed = cols.some((c) => c.pk);
										const cursors = cols.filter((c) => c.cursor);
										const m = modes[t] ?? { mode: 'full' };
										const setM = (patch: Partial<Mode>) =>
											setModes((x) => ({
												...x,
												[t]: { ...m, ...patch } as Mode,
											}));
										return (
											<tr key={t}>
												<td>{t}</td>
												<td>
													<select
														className={s.select}
														aria-label={`How ${t} loads`}
														value={m.mode}
														onChange={(e) =>
															setM(
																e.target.value === 'incremental'
																	? {
																			mode: 'incremental',
																			cursor: cursors[0]
																				?.name,
																			lookback: 3,
																		}
																	: { mode: 'full' },
															)
														}
													>
														<option value="full">Full copy</option>
														<option
															value="incremental"
															disabled={!keyed || !cursors.length}
														>
															Incremental
															{!keyed
																? ' (needs a key)'
																: !cursors.length
																	? ' (needs a date column)'
																	: ''}
														</option>
													</select>
												</td>
												<td>
													{m.mode === 'incremental' ? (
														<select
															className={s.select}
															aria-label={`Cursor of ${t}`}
															value={m.cursor}
															onChange={(e) =>
																setM({ cursor: e.target.value })
															}
														>
															{cursors.map((c) => (
																<option key={c.name} value={c.name}>
																	{c.name} ({c.cursor})
																</option>
															))}
														</select>
													) : (
														'—'
													)}
												</td>
												<td className={s.num}>
													{m.mode === 'incremental' ? (
														<input
															className={s.select}
															style={{ width: 90 }}
															type="number"
															min={0}
															max={366}
															aria-label={`Look-back of ${t}`}
															value={m.lookback ?? 3}
															onChange={(e) =>
																setM({
																	lookback: Number(
																		e.target.value,
																	),
																})
															}
														/>
													) : (
														'—'
													)}
												</td>
											</tr>
										);
									})}
								</tbody>
							</table>
						</div>
						<div className={s.actions}>
							<button
								type="button"
								className={s.primary}
								disabled={busy || name.trim().length < 3 || schema.length < 2}
								onClick={() =>
									call(async () => {
										const r = await api<Pipeline>(
											'/api/data-operations/pipelines',
											{
												method: 'POST',
												body: {
													name,
													source_db: db,
													tables,
													target_schema: schema,
													schedule,
													modes,
													schema_policy: policy,
												},
											},
										);
										set({ p: r.pipeline_id, step: 3 });
									})
								}
							>
								{busy ? 'Creating…' : 'Create the pipeline'}
							</button>
						</div>
					</>
				);
			case 4:
				return (
					<>
						<h3 className={s.cardTitle}>Source to warehouse</h3>
						<p className={s.cardSub}>
							Each column lands under its own name and type; what is checked on every
							run is shown.
						</p>
						<div className={s.tableWrap}>
							<table className={s.table}>
								<thead>
									<tr>
										<th>Source</th>
										<th>Warehouse</th>
										<th>Type</th>
										<th>Checked</th>
									</tr>
								</thead>
								<tbody>
									{(p?.mapping ?? []).map((m) => (
										<tr key={m.source}>
											<td>{m.source}</td>
											<td>{m.target}</td>
											<td className={s.muted}>{m.type}</td>
											<td>{m.checked ?? '—'}</td>
										</tr>
									))}
								</tbody>
							</table>
						</div>
					</>
				);
			case 5:
				return (
					<>
						<h3 className={s.cardTitle}>Run it in Dagster</h3>
						<p className={s.cardSub}>
							The checks run before the load commits; one failed check rolls the whole
							load back.
						</p>
						<div className={s.actions}>
							<button
								type="button"
								className={s.primary}
								disabled={
									busy ||
									!dagsterUp ||
									(!!dagRun &&
										!['SUCCESS', 'FAILURE', 'CANCELED'].includes(dagRun.status))
								}
								onClick={() =>
									call(async () => {
										const r = await api<{
											dagster_run_id: string;
											url: string;
										}>(`/api/data-operations/pipelines/${p?.pipeline_id}/run`, {
											method: 'POST',
										});
										setDagRun({
											runId: r.dagster_run_id,
											status: 'QUEUED',
											url: r.url,
										});
									})
								}
							>
								{last ? 'Run again' : 'Run now'}
							</button>
							{dagRun && (
								<>
									<Status value={dagRun.status} />
									{p?.full_ui && (
										<a
											className={s.link}
											href={dagRun.url}
											target="_blank"
											rel="noreferrer"
										>
											This run in Dagster
										</a>
									)}
								</>
							)}
						</div>
						{!dagsterUp && (
							<p className={s.msgBad}>
								Dagster is not reachable: nothing can run now.
							</p>
						)}
						{last ? (
							<>
								<p className={s.cardSub}>
									Latest run {when(last.started_at)} ·{' '}
									<Status value={last.status} />{' '}
									{Object.values(last.counts)
										.reduce((a, b) => a + b, 0)
										.toLocaleString('en-GB')}{' '}
									rows · {last.checks.filter((c) => c.ok).length} of{' '}
									{last.checks.length} checks passed
								</p>
								{last.error && <p className={s.msgBad}>{last.error}</p>}
								{last.load && (
									<p className={s.cardSub}>
										{Object.entries(last.load)
											.map(
												([t, l]) =>
													`${t}: ${l.mode}${l.since ? ` from ${l.since} less ${l.lookback}` : ''}, ${l.rows_loaded.toLocaleString('en-GB')} rows loaded`,
											)
											.join(' · ')}
									</p>
								)}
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
											{last.checks.map((c, i) => (
												<tr key={i}>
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
							</>
						) : (
							<p className={s.empty}>
								Not run yet: the checks appear here after the first run.
							</p>
						)}
					</>
				);
			case 6:
				return (
					<>
						<h3 className={s.cardTitle}>Publish</h3>
						<p className={s.cardSub}>
							The catalog reads the warehouse again and the semantic layer compiles
							it: the new tables get their terms, which a person still certifies.
						</p>
						<div className={s.actions}>
							<button
								type="button"
								className={s.primary}
								disabled={busy || last?.status !== 'SUCCEEDED'}
								onClick={() =>
									call(async () => {
										await api(
											`/api/data-operations/pipelines/${p?.pipeline_id}/publish`,
											{
												method: 'POST',
											},
										);
										await qc.invalidateQueries({
											queryKey: ['dops-pipeline', pid],
										});
									})
								}
							>
								{p?.published_at ? 'Publish again' : 'Publish'}
							</button>
							<button
								type="button"
								className={s.secondary}
								onClick={() =>
									qc.invalidateQueries({ queryKey: ['dops-pipeline', pid] })
								}
							>
								Refresh
							</button>
						</div>
						{last?.status !== 'SUCCEEDED' && (
							<p className={s.msgBad}>Publish after a run whose checks all passed.</p>
						)}
						{p?.published_at && (
							<p className={s.msgOk}>
								Published {when(p.published_at)}: the catalog reads the warehouse ·{' '}
								{p.warehouse_terms.filter((t) => t.term).length} of{' '}
								{p.tables.length} tables have their term so far
							</p>
						)}
						{p?.published_at && p.warehouse_terms.some((t) => !t.term) && (
							<p className={s.cardSub}>
								{p.compile.running
									? 'The semantic compilation is running: it compiles every database of the platform in turn, so the new tables get their terms when it reaches the warehouse. This can take some minutes; Refresh shows the progress.'
									: p.compile.running === false
										? 'The semantic compilation is not running now. Publish again to ask for it.'
										: 'The semantic compilation’s state could not be read.'}
							</p>
						)}
						<TermsTable p={p} />
					</>
				);
			case 7:
				return (
					<>
						<h3 className={s.cardTitle}>From source to ontology</h3>
						<div className={s.tableWrap}>
							<table className={s.table}>
								<thead>
									<tr>
										<th>Source</th>
										<th>Pipeline</th>
										<th>Warehouse</th>
										<th>Term</th>
									</tr>
								</thead>
								<tbody>
									{(p?.tables ?? []).map((t) => {
										const name = t.split('.')[1];
										const term = p?.warehouse_terms.find(
											(x) => x.table === name,
										);
										return (
											<tr key={t}>
												<td>
													{p?.source_db}.{t}
												</td>
												<td>{p?.name}</td>
												<td>
													{p?.target_schema}.{name}
												</td>
												<td>
													{term?.term ?? 'not compiled yet'}
													{term?.term && (
														<div className={s.muted}>
															{term.certified
																? 'certified'
																: 'not certified yet'}
														</div>
													)}
												</td>
											</tr>
										);
									})}
								</tbody>
							</table>
						</div>
					</>
				);
			default:
				return (
					<>
						<div className={s.cardHead}>
							<h3 className={s.cardTitle}>{p?.name}</h3>
							{p?.full_ui && (
								<a
									className={s.link}
									href={p.graph}
									target="_blank"
									rel="noreferrer"
								>
									Asset graph in Dagster
								</a>
							)}
						</div>
						<p className={s.cardSub}>
							{p?.schedule === 'daily'
								? 'Dagster runs it every day at 06:30.'
								: 'It runs when someone runs it (Quality, or the job in Dagster).'}
						</p>
						<div className={s.tableWrap}>
							<table className={s.table}>
								<thead>
									<tr>
										<th>Started</th>
										<th>Status</th>
										<th className={s.num}>Rows</th>
										<th>Checks</th>
										<th>{p?.full_ui ? 'Dagster' : 'Run by'}</th>
									</tr>
								</thead>
								<tbody>
									{(p?.runs ?? []).map((r) => (
										<tr key={r.run_id}>
											<td>{when(r.started_at)}</td>
											<td>
												<Status value={r.status} />
											</td>
											<td className={s.num}>
												{Object.values(r.counts)
													.reduce((a, b) => a + b, 0)
													.toLocaleString('en-GB')}
											</td>
											<td>
												{r.checks.filter((c) => c.ok).length} of{' '}
												{r.checks.length}
											</td>
											<td>
												{p?.full_ui ? (
													<a
														className={s.link}
														href={r.dagster_url}
														target="_blank"
														rel="noreferrer"
													>
														Run
													</a>
												) : (
													'Dagster'
												)}
											</td>
										</tr>
									))}
								</tbody>
							</table>
						</div>
						<h3 className={s.cardTitle}>Tables</h3>
						<div className={s.tableWrap}>
							<table className={s.table}>
								<thead>
									<tr>
										<th>Table</th>
										<th>Load</th>
										<th>Loaded up to</th>
										<th />
									</tr>
								</thead>
								<tbody>
									{(p?.tables_state ?? []).map((t) => (
										<tr key={t.table}>
											<td>{t.table}</td>
											<td>
												{t.mode === 'incremental'
													? `Incremental by ${t.cursor}, look-back ${t.lookback}`
													: 'Full copy'}
											</td>
											<td>
												{t.mode !== 'incremental'
													? 'every run loads it all'
													: t.watermark
														? `${t.cursor} ${t.watermark}`
														: 'next run loads it in full'}
											</td>
											<td>
												{t.mode === 'incremental' && t.watermark && (
													<button
														type="button"
														className={s.secondary}
														onClick={() =>
															setReasonFor({
																kind: 'resync',
																table: t.table,
															})
														}
													>
														Re-sync
													</button>
												)}
											</td>
										</tr>
									))}
								</tbody>
							</table>
						</div>
						<h3 className={s.cardTitle}>Source schema</h3>
						{p?.schema_blocks.length ? (
							<>
								<p className={s.msgBad}>
									The next run stops: {p.schema_blocks.join('; ')}.
								</p>
								<div className={s.actions}>
									<button
										type="button"
										className={s.primary}
										onClick={() => setReasonFor({ kind: 'approve' })}
									>
										Approve the new schema
									</button>
								</div>
							</>
						) : (
							<p className={s.cardSub}>
								{p && Object.keys(p.schema_diff).length
									? `New columns will be added on the next run (${Object.entries(
											p.schema_diff,
										)
											.map(([t, d]) => `${t}: ${d.added.join(', ')}`)
											.join('; ')}).`
									: 'The source matches the schema the pipeline expects.'}{' '}
								{p?.schema_policy === 'add_columns'
									? 'New columns are added by themselves; anything else stops the run.'
									: 'Any change stops the run until a person approves it.'}
							</p>
						)}
						{p?.events.length ? (
							<>
								<h3 className={s.cardTitle}>Actions</h3>
								<div className={s.list} style={{ maxHeight: 'none' }}>
									{p.events.map((e, i) => (
										<div key={i} className={s.row}>
											<span className={s.rowMain}>
												<span className={s.rowTitle}>
													{e.action.charAt(0).toUpperCase() +
														e.action.slice(1)}
												</span>
												<span className={s.rowSub}>
													{e.by} · {when(e.at)} · {e.detail}
												</span>
											</span>
										</div>
									))}
								</div>
							</>
						) : null}
						{reasonFor && (
							<Dialog
								title={
									reasonFor.kind === 'resync'
										? `Re-sync ${reasonFor.table}`
										: 'Approve the source’s new schema'
								}
								sub={
									reasonFor.kind === 'resync'
										? 'The next run loads this table in full and starts its cursor again.'
										: 'The current schema becomes the expected one; the tables that changed load in full on the next run.'
								}
								onClose={() => setReasonFor(null)}
							>
								<div className={s.detail}>
									<label className={s.field}>
										Reason
										<input
											value={reason}
											onChange={(e) => setReason(e.target.value)}
										/>
									</label>
									<div className={s.actions}>
										<button
											type="button"
											className={s.primary}
											disabled={busy || reason.trim().length < 8}
											onClick={() =>
												call(async () => {
													await api(
														reasonFor.kind === 'resync'
															? `/api/data-operations/pipelines/${pid}/tables/${encodeURIComponent(reasonFor.table ?? '')}/resync`
															: `/api/data-operations/pipelines/${pid}/schema/approve`,
														{ method: 'POST', body: { reason } },
													);
													setReasonFor(null);
													setReason('');
													await qc.invalidateQueries({
														queryKey: ['dops-pipeline', pid],
													});
												})
											}
										>
											{reasonFor.kind === 'resync' ? 'Re-sync' : 'Approve'}
										</button>
									</div>
								</div>
							</Dialog>
						)}
					</>
				);
		}
	})();

	return (
		<>
			<button type="button" className={s.back} onClick={exit}>
				‹ Data operations
			</button>
			{tour ? (
				<section className={s.guide} aria-label="Tutorial">
					<div className={s.cardHead}>
						<span className={s.guideTitle}>
							Tutorial · Connect Corvane&rsquo;s treasury system · {step + 1} of{' '}
							{STEPS.length}
						</span>
						<button type="button" className={s.link} onClick={exit}>
							End the tutorial
						</button>
					</div>
					<ol className={s.guideBar}>
						{STEPS.map((x, i) => (
							<li
								key={x}
								className={i === step ? s.guideOn : i < step ? s.guideDone : ''}
							>
								{x}
							</li>
						))}
					</ol>
					<p className={s.p}>{TREASURY.guide[step]}</p>
				</section>
			) : (
				<ol className={s.steps} aria-label="Steps">
					{STEPS.map((x, i) => (
						<li key={x}>
							<button
								type="button"
								className={`${s.step} ${i === step ? s.stepOn : ''}`}
								aria-current={i === step ? 'step' : undefined}
								onClick={() => go(i)}
								disabled={i > step && !(i === step + 1 && canNext)}
							>
								<span className={s.stepNo}>{i < step ? '✓' : i + 1}</span>
								{x}
							</button>
						</li>
					))}
				</ol>
			)}
			{/* the step fills the page down to the bottom edge, its Back / Next at the foot (owner, 20 Nov 2026) */}
			<section className={`${s.card} ${s.fill}`}>
				{body}
				{err && <p className={s.msgBad}>{err}</p>}
				<div className={s.actions} style={{ justifyContent: 'space-between' }}>
					<button
						type="button"
						className={s.secondary}
						onClick={() => (step === 0 ? exit() : go(step - 1))}
					>
						{step === 0 ? '← Back to sources' : '← Back'}
					</button>
					{step < STEPS.length - 1 ? (
						<button
							type="button"
							className={s.primary}
							disabled={!canNext}
							onClick={() =>
								step === 2 ? set({ t: tables.join(','), step: 3 }) : go(step + 1)
							}
						>
							Next: {STEPS[step + 1]}
						</button>
					) : (
						<button type="button" className={s.primary} onClick={exit}>
							Done
						</button>
					)}
				</div>
			</section>
		</>
	);
}

function TermsTable({ p }: { p?: Pipeline }) {
	if (!p?.published_at) return null;
	return (
		<div className={s.tableWrap}>
			<table className={s.table}>
				<thead>
					<tr>
						<th>Warehouse table</th>
						<th>Term</th>
					</tr>
				</thead>
				<tbody>
					{p.tables.map((t) => {
						const name = t.split('.')[1];
						const term = p.warehouse_terms.find((x) => x.table === name);
						return (
							<tr key={t}>
								<td>
									{p.target_schema}.{name}
								</td>
								<td>
									{term?.term ??
										(term
											? p.compile.running
												? 'waiting for the semantic compilation'
												: 'not compiled: publish again'
											: 'the catalog is reading it…')}
								</td>
							</tr>
						);
					})}
				</tbody>
			</table>
		</div>
	);
}
