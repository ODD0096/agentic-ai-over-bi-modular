'use client';

/* Tests: expectations for your organisation's own answers, run end to end on its own data.
   Each case says what to try (a chat question, a tile's analysis, a headline figure on a dashboard) and
   what must come out (the ground truth as SQL on the organisation's data, a tolerance, optionally a
   phrase). The server runs it the way a person would (the chat agent as the person who starts the run,
   the dashboard's own analysis and figures), runs the ground truth and the agent's own SQL again, and
   keeps every check with its evidence. Every organisation has its own cases, runs and ratings.
   The User criteria tab rates answers the way users judge them: an AI judge on every run, and
   people's own ratings of runs and chat answers (UserCriteria.tsx). */

import { useCallback, useEffect, useMemo, useState } from 'react';
import { Scorecard, UserCriteriaView, type RatedRun } from './UserCriteria';
import { SkillTests } from './SkillTests';
import styles from './tests.module.css';
import { failText, plainError } from '@/lib/failText';

type Kind = 'chat' | 'tile' | 'kpi';
type Check = { name: string; pass: boolean; detail: string };
type Case = {
	id: number;
	name: string;
	kind: Kind;
	input: string;
	expected_sql: string;
	tolerance_pct: number;
	expected_text: string;
	last_status: 'pass' | 'fail' | 'error' | 'running' | null;
	last_started: string | null;
	last_seconds: number | null;
	last_checks: Check[] | null;
	running: boolean;
};
type Run = RatedRun & {
	id: number;
	status: string;
	started_at: string;
	finished_at: string | null;
	result: {
		status: string;
		error?: string;
		seconds?: number;
		checks: Check[];
		evidence?: {
			answer_text?: string;
			agent_sql?: string | null;
			evidence_text?: string | null;
			expected_rows?: Record<string, unknown>[];
			agent_rows?: Record<string, unknown>[];
			displayed_numbers?: string[];
			screenshot?: string;
		};
	} | null;
};

const KIND_LABEL: Record<Kind, string> = {
	chat: 'Chat question',
	tile: 'Tile analysis',
	kpi: 'Headline figure',
};
// what a new case can name, from the reader's own dashboards (GET /api/tests/context)
type Context = { organisation: string; tiles: string[]; kpis: string[]; sql_example: string };
const examples = (xs: string[] | undefined) =>
	xs && xs.length ? `, e.g. ${xs.slice(0, 4).join(', ')}` : '';
const inputHint = (kind: Kind, ctx: Context | null) =>
	kind === 'chat'
		? 'The question, as a person would ask it'
		: kind === 'tile'
			? `The tile's title on one of your dashboards${examples(ctx?.tiles)}`
			: `The headline figure's label on one of your dashboards${examples(ctx?.kpis)}`;
const EMPTY: Omit<
	Case,
	'id' | 'last_status' | 'last_started' | 'last_seconds' | 'last_checks' | 'running'
> = {
	name: '',
	kind: 'chat',
	input: '',
	expected_sql: '',
	tolerance_pct: 0.5,
	expected_text: '',
};

async function api<T>(url: string, method = 'GET', body?: unknown): Promise<T> {
	const res = await fetch(url, {
		method,
		headers: body ? { 'Content-Type': 'application/json' } : undefined,
		body: body ? JSON.stringify(body) : undefined,
		cache: 'no-store',
	});
	if (!res.ok) {
		let msg = failText(res.status);
		try {
			const b = await res.json();
			msg = b.detail ?? b.error ?? msg;
		} catch {
			/* keep */
		}
		throw new Error(msg);
	}
	return res.json() as Promise<T>;
}

const statusOf = (c: Case) => (c.running ? 'running' : (c.last_status ?? 'never'));
const when = (iso: string | null) =>
	iso
		? new Date(iso).toLocaleString('en-GB', {
				day: 'numeric',
				month: 'short',
				hour: '2-digit',
				minute: '2-digit',
			})
		: '';

export const TestsView = () => {
	const [cases, setCases] = useState<Case[] | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [selected, setSelected] = useState<number | 'new' | null>(null);
	const [tab, setTab] = useState<'cases' | 'criteria' | 'skills'>('cases');

	const load = useCallback(async () => {
		try {
			setCases(await api<Case[]>('/api/tests'));
		} catch (e) {
			setError(plainError(e));
		}
	}, []);

	useEffect(() => {
		let live = true;
		api<Case[]>('/api/tests')
			.then((d) => live && setCases(d))
			.catch((e) => live && setError(plainError(e)));
		return () => {
			live = false;
		};
	}, []);

	// while something runs, refresh every few seconds
	const anyRunning = cases?.some((c) => c.running) ?? false;
	useEffect(() => {
		if (!anyRunning) return;
		const t = setInterval(() => void load(), 3000);
		return () => clearInterval(t);
	}, [anyRunning, load]);

	const counts = useMemo(() => {
		const c = { pass: 0, fail: 0, error: 0, never: 0, running: 0 };
		for (const x of cases ?? []) c[statusOf(x) as keyof typeof c] += 1;
		return c;
	}, [cases]);

	const runAll = async () => {
		await api('/api/tests/run-all', 'POST');
		await load();
	};
	const current =
		typeof selected === 'number' ? cases?.find((c) => c.id === selected) : undefined;

	return (
		<div className={styles.page}>
			<div className={styles.inner}>
				<header className={styles.top}>
					<div>
						<h1 className={styles.h1}>Tests</h1>
						<p className={styles.sub}>
							Expectations checked end to end on your organisation&apos;s own data:
							the answer as a person gets it, against the ground truth from the data
							itself.
						</p>
					</div>
					<div className={styles.actions}>
						<button
							type="button"
							className={styles.ghost}
							onClick={() => {
								setTab('cases');
								setSelected('new');
							}}
						>
							+ New test
						</button>
						<button
							type="button"
							className={styles.primary}
							onClick={runAll}
							disabled={anyRunning || !cases?.length}
						>
							{anyRunning ? 'Running…' : '▶ Run all'}
						</button>
					</div>
				</header>

				<div className={styles.tabs} role="tablist" aria-label="Tests">
					<button
						type="button"
						role="tab"
						aria-selected={tab === 'cases'}
						className={tab === 'cases' ? styles.tabOn : styles.tab}
						onClick={() => setTab('cases')}
					>
						Cases
					</button>
					<button
						type="button"
						role="tab"
						aria-selected={tab === 'criteria'}
						className={tab === 'criteria' ? styles.tabOn : styles.tab}
						onClick={() => setTab('criteria')}
					>
						User criteria
					</button>
					<button
						type="button"
						role="tab"
						aria-selected={tab === 'skills'}
						className={tab === 'skills' ? styles.tabOn : styles.tab}
						onClick={() => setTab('skills')}
					>
						Skill tests
					</button>
				</div>

				{tab === 'skills' ? (
					<SkillTests />
				) : tab === 'criteria' ? (
					<UserCriteriaView />
				) : (
					<>
						<div className={styles.summary}>
							<span className={styles.sPass}>{counts.pass} passed</span>
							<span className={styles.sFail}>{counts.fail} failed</span>
							<span className={styles.sErr}>{counts.error} errors</span>
							<span className={styles.sNever}>{counts.never} not run</span>
							{counts.running > 0 && (
								<span className={styles.sRun}>{counts.running} running</span>
							)}
						</div>
						{error && <p className={styles.error}>{error}</p>}

						<div className={styles.layout}>
							<ul className={styles.list} aria-label="Test cases">
								{(cases ?? []).map((c) => (
									<li key={c.id}>
										<button
											type="button"
											className={`${styles.item} ${selected === c.id ? styles.itemOn : ''}`}
											onClick={() => setSelected(c.id)}
										>
											<span
												className={`${styles.dot} ${styles[`d_${statusOf(c)}`]}`}
												aria-label={statusOf(c)}
											/>
											<span className={styles.itemText}>
												<b>{c.name}</b>
												<small>
													{KIND_LABEL[c.kind]}
													{c.last_started
														? ` · ${when(c.last_started)}`
														: ''}
													{c.last_seconds ? ` · ${c.last_seconds}s` : ''}
												</small>
											</span>
										</button>
									</li>
								))}
								{cases && !cases.length && (
									<li className={styles.empty}>No tests yet.</li>
								)}
							</ul>

							<section className={styles.detail}>
								{selected === 'new' ? (
									<Editor
										key="new"
										initial={EMPTY}
										onSaved={async (id) => {
											await load();
											setSelected(id);
										}}
									/>
								) : current ? (
									<CaseDetail
										key={current.id}
										c={current}
										onChanged={load}
										onDeleted={async () => {
											setSelected(null);
											await load();
										}}
									/>
								) : (
									<div className={styles.placeholder}>
										<p>
											Pick a test to see its expectation and its latest run,
											or create a new one.
										</p>
									</div>
								)}
							</section>
						</div>
					</>
				)}
			</div>
		</div>
	);
};

function CaseDetail({
	c,
	onChanged,
	onDeleted,
}: {
	c: Case;
	onChanged: () => Promise<void>;
	onDeleted: () => Promise<void>;
}) {
	const [editing, setEditing] = useState(false);
	const [runs, setRuns] = useState<Run[] | null>(null);
	const [confirm, setConfirm] = useState(false);
	const [tick, setTick] = useState(0);

	useEffect(() => {
		let live = true;
		api<Run[]>(`/api/tests/${c.id}/runs?limit=5`)
			.then((d) => live && setRuns(d))
			.catch(() => undefined);
		return () => {
			live = false;
		};
	}, [c.id, c.last_started, c.running, tick]);

	const run = async () => {
		await api(`/api/tests/${c.id}/run`, 'POST');
		await onChanged();
	};
	const remove = async () => {
		await api(`/api/tests/${c.id}`, 'DELETE');
		await onDeleted();
	};

	if (editing)
		return (
			<Editor
				id={c.id}
				initial={c}
				onSaved={async () => {
					setEditing(false);
					await onChanged();
				}}
				onCancel={() => setEditing(false)}
			/>
		);

	const latest = runs?.[0];
	return (
		<div className={styles.detailInner}>
			<div className={styles.detailHead}>
				<div>
					<p className={styles.eyebrow}>{KIND_LABEL[c.kind]}</p>
					<h2 className={styles.h2}>{c.name}</h2>
				</div>
				<div className={styles.actions}>
					<button type="button" className={styles.ghost} onClick={() => setEditing(true)}>
						Edit
					</button>
					{confirm ? (
						<>
							<button type="button" className={styles.danger} onClick={remove}>
								Delete test
							</button>
							<button
								type="button"
								className={styles.ghost}
								onClick={() => setConfirm(false)}
							>
								Keep
							</button>
						</>
					) : (
						<button
							type="button"
							className={styles.ghost}
							onClick={() => setConfirm(true)}
						>
							Delete
						</button>
					)}
					<button
						type="button"
						className={styles.primary}
						onClick={run}
						disabled={c.running}
					>
						{c.running ? 'Running…' : '▶ Run'}
					</button>
				</div>
			</div>

			<div className={styles.expect}>
				<div>
					<span>Input</span>
					<p>{c.input}</p>
				</div>
				<div>
					<span>Expected (ground truth)</span>
					<pre>{c.expected_sql || '—'}</pre>
				</div>
				<div className={styles.expectRow}>
					<div>
						<span>Tolerance</span>
						<p>{c.tolerance_pct}%</p>
					</div>
					<div>
						<span>Must mention</span>
						<p>{c.expected_text || '—'}</p>
					</div>
				</div>
			</div>

			{c.running && (
				<p className={styles.runningNote}>
					<span className={styles.spin} /> Running: asking the app and checking the
					figures against the data…
				</p>
			)}

			{latest?.result ? (
				<>
					<RunView run={latest} />
					{latest.status !== 'error' && latest.status !== 'running' && (
						<Scorecard
							key={latest.id}
							run={latest}
							onChanged={() => setTick((t) => t + 1)}
						/>
					)}
				</>
			) : runs === null ? (
				<p className={styles.muted}>Loading the latest run…</p>
			) : (
				!c.running && <p className={styles.muted}>Not run yet.</p>
			)}

			{runs && runs.length > 1 && (
				<div className={styles.history}>
					<span>Earlier runs</span>
					{runs.slice(1).map((r) => (
						<span key={r.id} className={`${styles.chip} ${styles[`c_${r.status}`]}`}>
							{r.status} · {when(r.started_at)}
						</span>
					))}
				</div>
			)}
		</div>
	);
}

function RunView({ run }: { run: Run }) {
	const r = run.result!;
	const ev = r.evidence ?? {};
	return (
		<div className={styles.run}>
			<div className={styles.runHead}>
				<span className={`${styles.badge} ${styles[`b_${r.status}`]}`}>{r.status}</span>
				<span className={styles.muted}>
					{when(run.started_at)}
					{r.seconds ? ` · ${r.seconds}s` : ''}
				</span>
			</div>
			{r.error && <p className={styles.error}>{r.error}</p>}
			<ul className={styles.checks}>
				{r.checks.map((ch, i) => (
					<li key={i} className={ch.pass ? styles.ok : styles.ko}>
						<span className={styles.mark}>{ch.pass ? '✓' : '✕'}</span>
						<div>
							<b>{ch.name}</b>
							<p>{ch.detail}</p>
						</div>
					</li>
				))}
			</ul>
			<div className={styles.evGrid}>
				{ev.screenshot && (
					<figure className={styles.shot}>
						<figcaption>What the app showed</figcaption>
						{/* eslint-disable-next-line @next/next/no-img-element */}
						<img
							src={`data:image/jpeg;base64,${ev.screenshot}`}
							alt="Screenshot of the app during the test"
						/>
					</figure>
				)}
				<div className={styles.evCol}>
					{ev.expected_rows && (
						<Rows title="Ground truth (from the data)" rows={ev.expected_rows} />
					)}
					{ev.agent_sql && (
						<div className={styles.evBox}>
							<span>The agent&apos;s SQL</span>
							<pre>{ev.agent_sql}</pre>
						</div>
					)}
					{ev.agent_rows && (
						<Rows title="The agent's SQL, run again on the data" rows={ev.agent_rows} />
					)}
					{ev.displayed_numbers && ev.displayed_numbers.length > 0 && (
						<div className={styles.evBox}>
							<span>Figures read from the answer</span>
							<p>{ev.displayed_numbers.join(' · ')}</p>
						</div>
					)}
					{ev.evidence_text && (
						<div className={styles.evBox}>
							<span>Evidence shown with the analysis</span>
							<p className={styles.evText}>{ev.evidence_text}</p>
						</div>
					)}
				</div>
			</div>
		</div>
	);
}

function Rows({ title, rows }: { title: string; rows: Record<string, unknown>[] }) {
	const cols = rows[0] ? Object.keys(rows[0]) : [];
	return (
		<div className={styles.evBox}>
			<span>{title}</span>
			{!rows.length ? (
				<p>No rows.</p>
			) : (
				<div className={styles.tableWrap}>
					<table>
						<thead>
							<tr>
								{cols.map((c) => (
									<th key={c}>{c}</th>
								))}
							</tr>
						</thead>
						<tbody>
							{rows.slice(0, 12).map((r, i) => (
								<tr key={i}>
									{cols.map((c) => (
										<td key={c}>{String(r[c] ?? '')}</td>
									))}
								</tr>
							))}
						</tbody>
					</table>
				</div>
			)}
		</div>
	);
}

function Editor({
	id,
	initial,
	onSaved,
	onCancel,
}: {
	id?: number;
	initial: typeof EMPTY;
	onSaved: (id: number) => void | Promise<void>;
	onCancel?: () => void;
}) {
	const [f, setF] = useState({
		name: initial.name,
		kind: initial.kind,
		input: initial.input,
		expected_sql: initial.expected_sql,
		tolerance_pct: initial.tolerance_pct,
		expected_text: initial.expected_text,
	});
	const [preview, setPreview] = useState<Record<string, unknown>[] | null>(null);
	const [msg, setMsg] = useState<string | null>(null);
	const [ctx, setCtx] = useState<Context | null>(null);
	const set = (k: keyof typeof f, v: string | number) => setF((x) => ({ ...x, [k]: v }));

	useEffect(() => {
		let live = true;
		api<Context>('/api/tests/context')
			.then((d) => live && setCtx(d))
			.catch(() => {
				/* the hints stay generic */
			});
		return () => {
			live = false;
		};
	}, []);

	const check = async () => {
		setMsg(null);
		try {
			setPreview(
				(
					await api<{ rows: Record<string, unknown>[] }>('/api/tests/check-sql', 'POST', {
						sql: f.expected_sql,
					})
				).rows,
			);
		} catch (e) {
			setPreview(null);
			setMsg(plainError(e));
		}
	};
	const save = async () => {
		setMsg(null);
		if (!f.name.trim() || !f.input.trim()) {
			setMsg('A test needs a name and an input.');
			return;
		}
		try {
			const res = id
				? await api<{ id: number }>(`/api/tests/${id}`, 'PUT', f)
				: await api<{ id: number }>('/api/tests', 'POST', f);
			await onSaved(res.id);
		} catch (e) {
			setMsg(plainError(e));
		}
	};

	return (
		<form
			className={styles.form}
			onSubmit={(e) => {
				e.preventDefault();
				void save();
			}}
		>
			<h2 className={styles.h2}>{id ? 'Edit test' : 'New test'}</h2>
			<label>
				<span>Name</span>
				<input
					id="test-name"
					value={f.name}
					onChange={(e) => set('name', e.target.value)}
					placeholder="e.g. Total revenue last quarter"
				/>
			</label>
			<label>
				<span>What to test</span>
				<select id="test-kind" value={f.kind} onChange={(e) => set('kind', e.target.value)}>
					<option value="chat">Chat question</option>
					<option value="tile">Tile analysis (evidence)</option>
					<option value="kpi">Headline figure on a dashboard</option>
				</select>
			</label>
			<label>
				<span>Input</span>
				<input
					id="test-input"
					value={f.input}
					onChange={(e) => set('input', e.target.value)}
					placeholder={inputHint(f.kind, ctx)}
				/>
				<small>{inputHint(f.kind, ctx)}</small>
			</label>
			<label>
				<span>Expected result (ground truth as SQL, read only)</span>
				<textarea
					id="test-sql"
					rows={5}
					value={f.expected_sql}
					onChange={(e) => set('expected_sql', e.target.value)}
					placeholder={ctx?.sql_example ?? 'SELECT count(*) FROM …'}
				/>
			</label>
			<div className={styles.formRow}>
				<button
					type="button"
					className={styles.ghost}
					onClick={check}
					disabled={!f.expected_sql.trim()}
				>
					Preview ground truth
				</button>
				{preview && <Rows title="Ground truth preview" rows={preview} />}
			</div>
			<div className={styles.formGrid}>
				<label>
					<span>Tolerance (%)</span>
					<input
						id="test-tol"
						type="number"
						step="0.1"
						min="0"
						value={f.tolerance_pct}
						onChange={(e) => set('tolerance_pct', Number(e.target.value))}
					/>
				</label>
				<label>
					<span>Must mention (optional)</span>
					<input
						id="test-text"
						value={f.expected_text}
						onChange={(e) => set('expected_text', e.target.value)}
						placeholder="e.g. a name the answer must contain"
					/>
				</label>
			</div>
			{msg && <p className={styles.error}>{msg}</p>}
			<div className={styles.actions}>
				<button type="submit" className={styles.primary}>
					Save test
				</button>
				{onCancel && (
					<button type="button" className={styles.ghost} onClick={onCancel}>
						Cancel
					</button>
				)}
			</div>
		</form>
	);
}
