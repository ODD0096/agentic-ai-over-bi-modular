'use client';

/* Run tracking, read from MLflow: every training run of the organisation with its engine, parameters and metrics.
   Select runs to compare their metrics side by side; open a run for its parameters, metrics, tags and artifacts.
   Lower is better for WAPE, MAE and |bias|; for interval coverage the target is the interval's level (80%). */

import { useEffect, useMemo, useState } from 'react';
import shared from '@/components/packs/packs.module.css';
import { api } from '@/lib/predict/api';
import styles from './insights.module.css';
import base from './predict.module.css';
import { plainError } from '@/lib/failText';

type Run = {
	run_id: string;
	run_name: string;
	experiment: string;
	status: string;
	start: number;
	duration_s: number | null;
	engine: string | null;
	params: Record<string, string>;
	metrics: Record<string, number | null>;
	model_version: { id: number; label: string; status: string; baseline: boolean } | null;
};
type Runs = {
	available: boolean;
	note?: string;
	experiments: { id: string; name: string }[];
	runs: Run[];
};
type Detail = {
	run_id: string;
	run_name: string;
	experiment: string;
	status: string;
	start: number;
	end: number | null;
	params: Record<string, string>;
	metrics: Record<string, number | null>;
	tags: Record<string, string>;
	artifacts: { path: string; is_dir: boolean; size: number | null }[];
};

const METRICS: { key: string; label: string; target?: number; abs?: boolean }[] = [
	{ key: 'rolling_wape', label: 'Rolling WAPE' },
	{ key: 'holdout_wape', label: 'Holdout WAPE' },
	{ key: 'rolling_bias', label: 'Rolling bias', abs: true },
	{ key: 'rolling_coverage80', label: '80% interval coverage', target: 0.8 },
];
const pct = (v: number | null | undefined) =>
	typeof v === 'number' ? `${(v * 100).toFixed(1)}%` : '—';
const when = (ms: number) =>
	new Date(ms).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' });
const COLORS = [
	'var(--ff-accent)',
	'#e0761f',
	'#168a4c',
	'#0b6bcb',
	'#b42318',
	'#7a5af8',
	'#8a6d00',
	'var(--ff-ink-series)',
];

function CompareChart({ runs, m }: { runs: Run[]; m: (typeof METRICS)[number] }) {
	const vals = runs.map((r) => r.metrics[m.key]);
	const shown = vals.map((v) => (typeof v === 'number' ? (m.abs ? Math.abs(v) : v) : null));
	const max = Math.max(...shown.map((v) => v ?? 0), m.target ?? 0, 1e-9);
	const best =
		m.target !== undefined
			? shown.reduce<number | null>(
					(b, v, i) =>
						v !== null &&
						(b === null ||
							Math.abs(v - m.target!) < Math.abs((shown[b] ?? 0) - m.target!))
							? i
							: b,
					null,
				)
			: shown.reduce<number | null>(
					(b, v, i) => (v !== null && (b === null || v < (shown[b] ?? Infinity)) ? i : b),
					null,
				);
	return (
		<div className={styles.mini}>
			<h4>
				{m.label}
				{m.target !== undefined ? ` (target ${pct(m.target)})` : ' (lower is better)'}
			</h4>
			{runs.map((r, i) => (
				<div
					key={r.run_id}
					className={styles.importance}
					style={{ gridTemplateColumns: 'minmax(90px,38%) 1fr 52px' }}
				>
					<span
						style={{
							overflow: 'hidden',
							textOverflow: 'ellipsis',
							whiteSpace: 'nowrap',
						}}
						title={r.run_name}
					>
						{r.run_name}
					</span>
					<span style={{ position: 'relative', height: 10 }}>
						<span
							style={{
								position: 'absolute',
								inset: '0 auto 0 0',
								width: `${((shown[i] ?? 0) / max) * 100}%`,
								borderRadius: 4,
								background: COLORS[i % COLORS.length],
								opacity: best === i ? 1 : 0.55,
							}}
						/>
						{m.target !== undefined && (
							<span
								style={{
									position: 'absolute',
									top: -3,
									bottom: -3,
									width: 2,
									left: `${(m.target / max) * 100}%`,
									background: 'var(--ff-fg)',
								}}
							/>
						)}
					</span>
					<span className={styles.wfVal} style={{ fontWeight: best === i ? 700 : 400 }}>
						{pct(vals[i])}
					</span>
				</div>
			))}
		</div>
	);
}

export function RunsView({ initialRun }: { initialRun?: string | null } = {}) {
	const [data, setData] = useState<Runs | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [exp, setExp] = useState('');
	const [sel, setSel] = useState<string[]>([]);
	const [detail, setDetail] = useState<Detail | null>(null);
	useEffect(() => {
		api<Runs>('/api/predict/insights/runs')
			.then(setData)
			.catch((e: Error) => setErr(plainError(e)));
	}, []);
	const runs = useMemo(
		() => (data?.runs ?? []).filter((r) => !exp || r.experiment === exp),
		[data, exp],
	);
	const chosen = runs.filter((r) => sel.includes(r.run_id));
	const compare = chosen.length
		? chosen
		: runs.filter((r) => r.experiment === runs[0]?.experiment).slice(0, 8);
	const open = async (id: string) => {
		try {
			setDetail(await api<Detail>(`/api/predict/insights/runs/${id}`));
		} catch (e) {
			setErr((e as Error).message);
		}
	};
	// a run asked for in the URL (a model card's "Training run") opens once the list is there
	useEffect(() => {
		if (!initialRun || !data) return;
		api<Detail>(`/api/predict/insights/runs/${initialRun}`)
			.then(setDetail)
			.catch((e: Error) => setErr(plainError(e)));
	}, [initialRun, data]);
	if (err) return <p className={shared.empty}>{err}</p>;
	if (!data) return <p className={styles.muted}>Loading the tracked runs…</p>;
	if (!data.available) return <p className={shared.empty}>{data.note}</p>;
	return (
		<div className={styles.runsLayout}>
			<section className={shared.card} aria-label="Tracked runs">
				<header className={shared.cardHead}>
					<div>
						<h2 className={shared.cardTitle}>Tracked runs</h2>
						<p className={shared.cardNote}>
							Every model trained in an experiment, as tracked in MLflow:{' '}
							{data.runs.length} runs in {data.experiments.length} prediction
							{data.experiments.length === 1 ? '' : 's'}. Tick runs to compare them.
						</p>
					</div>
					<select
						className={base.input}
						aria-label="Prediction"
						value={exp}
						onChange={(e) => (setExp(e.target.value), setSel([]))}
						style={{ maxWidth: 280 }}
					>
						<option value="">All predictions</option>
						{data.experiments.map((e) => (
							<option key={e.id} value={e.name}>
								{e.name.replace(/^spec-\d+-/, '')}
							</option>
						))}
					</select>
				</header>
				<div className={shared.cardBody}>
					<div className={shared.tableWrap}>
						<table className={shared.table}>
							<thead>
								<tr>
									<th />
									<th>Run</th>
									<th>Prediction</th>
									<th>Started</th>
									<th className={shared.num}>Duration</th>
									<th className={shared.num}>Rolling WAPE</th>
									<th className={shared.num}>Holdout WAPE</th>
									<th className={shared.num}>Bias</th>
									<th className={shared.num}>80% cov.</th>
									<th>Model version</th>
								</tr>
							</thead>
							<tbody>
								{runs.map((r) => (
									<tr key={r.run_id}>
										<td>
											<input
												type="checkbox"
												aria-label={`Compare ${r.run_name}`}
												checked={sel.includes(r.run_id)}
												onChange={(e) =>
													setSel((s) =>
														e.target.checked
															? [...s, r.run_id]
															: s.filter((x) => x !== r.run_id),
													)
												}
											/>
										</td>
										<td>
											<button
												type="button"
												className={styles.linkBtn}
												onClick={() => open(r.run_id)}
											>
												{r.run_name}
											</button>
										</td>
										<td>{r.experiment.replace(/^spec-\d+-/, '')}</td>
										<td>{when(r.start)}</td>
										<td className={shared.num}>
											{r.duration_s !== null ? `${r.duration_s}s` : '—'}
										</td>
										<td className={shared.num}>
											{pct(r.metrics.rolling_wape)}
										</td>
										<td className={shared.num}>
											{pct(r.metrics.holdout_wape)}
										</td>
										<td className={shared.num}>
											{pct(r.metrics.rolling_bias)}
										</td>
										<td className={shared.num}>
											{pct(r.metrics.rolling_coverage80)}
										</td>
										<td>
											{r.model_version ? (
												<span
													className={`${base.chip} ${base[`chip_${r.model_version.status}`] ?? base.chip_neutral}`}
												>
													{r.model_version.label} ·{' '}
													{r.model_version.baseline
														? 'baseline'
														: r.model_version.status}
												</span>
											) : (
												'—'
											)}
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
					{!runs.length && (
						<p className={shared.empty}>
							No tracked runs yet: run an experiment first.
						</p>
					)}
				</div>
			</section>
			{compare.length > 0 && (
				<section className={shared.card} aria-label="Metric comparison">
					<header className={shared.cardHead}>
						<div>
							<h2 className={shared.cardTitle}>Metric comparison</h2>
							<p className={shared.cardNote}>
								{chosen.length
									? `${chosen.length} selected run${chosen.length > 1 ? 's' : ''}`
									: `The runs of ${compare[0].experiment.replace(/^spec-\d+-/, '')} (tick runs above to choose)`}
								. The best value per metric is drawn solid.
							</p>
						</div>
					</header>
					<div className={shared.cardBody}>
						<div className={styles.compareGrid}>
							{METRICS.map((m) => (
								<CompareChart key={m.key} runs={compare} m={m} />
							))}
						</div>
					</div>
				</section>
			)}
			{detail && (
				<>
					<div className={base.scrim} onClick={() => setDetail(null)} />
					<aside
						className={base.drawer}
						role="dialog"
						aria-label={`Run ${detail.run_name}`}
					>
						<div className={shared.top}>
							<div>
								<h2 className={shared.cardTitle} style={{ fontSize: '1.2rem' }}>
									{detail.run_name}
								</h2>
								<p className={base.small}>
									{detail.experiment.replace(/^spec-\d+-/, '')} ·{' '}
									{when(detail.start)} ·{' '}
									{detail.end
										? `${Math.round((detail.end - detail.start) / 100) / 10}s`
										: 'running'}{' '}
									· {detail.status.toLowerCase()}
								</p>
							</div>

							<button
								type="button"
								className={base.btn}
								onClick={() => setDetail(null)}
							>
								Close
							</button>
						</div>
						<p className={base.small} style={{ margin: 0 }}>
							Run ID <code>{detail.run_id}</code>
						</p>
						{[
							[
								'Metrics',
								Object.entries(detail.metrics).map(([k, v]) => [
									k.replace(/_/g, ' '),
									/wape|bias|coverage/.test(k)
										? pct(v)
										: v === null
											? '—'
											: v.toLocaleString('en-GB', {
													maximumFractionDigits: 2,
												}),
								]),
							],
							['Parameters', Object.entries(detail.params)],
							['Tags', Object.entries(detail.tags)],
						].map(([title, rows]) => (
							<section key={title as string} className={shared.card}>
								<h3 className={shared.cardTitle}>
									{title as string} ({(rows as string[][]).length})
								</h3>
								<dl className={base.kv}>
									{(rows as string[][]).map(([k, v]) => (
										<FragmentRow key={k} k={k} v={String(v)} />
									))}
								</dl>
							</section>
						))}
						<section className={shared.card}>
							<h3 className={shared.cardTitle}>Artifacts</h3>
							<ul className={styles.tree}>
								{detail.artifacts.map((a) => (
									<li
										key={a.path}
										style={{ paddingLeft: (a.path.split('/').length - 1) * 14 }}
									>
										{a.is_dir ? '▸ ' : '· '}
										{a.path.split('/').pop()}
										{a.size ? ` (${(a.size / 1024).toFixed(1)} kB)` : ''}
									</li>
								))}
								{!detail.artifacts.length && <li>None</li>}
							</ul>
						</section>
					</aside>
				</>
			)}
		</div>
	);
}

function FragmentRow({ k, v }: { k: string; v: string }) {
	return (
		<>
			<dt>{k}</dt>
			<dd style={{ overflowWrap: 'anywhere' }}>{v}</dd>
		</>
	);
}
