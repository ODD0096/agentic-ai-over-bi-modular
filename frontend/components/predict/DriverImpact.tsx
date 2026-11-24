'use client';

/* How a forecast is built up, as a waterfall: a starting point, what each input adds or takes away, the forecast.
   Lag-feature model: SHAP values of the step model at the forecast origin (they add up exactly to the forecast).
   Statistical models use no inputs: their forecast is split into the history's level, the season of the target month
   and the model's own trend. Below it, the overall importance of each input across the training data. */

import { useEffect, useState } from 'react';
import { fmt, monthYear } from '@/components/packs/charts';
import { api } from '@/lib/predict/api';
import { DriverTimeline } from './DriverTimeline';
import { DriverXY } from './DriverXY';
import styles from './insights.module.css';
import base from './predict.module.css';
import { plainError } from '@/lib/failText';

type Drivers = {
	engine: string;
	engine_name: string;
	unit: string | null;
	step: number;
	horizon: number;
	target_date: string;
	last_actual: { period: string; value: number };
	forecast: number;
	method: string;
	start: { label: string; value: number };
	steps: { label: string; input: string; impact: number; kind?: string; why?: string }[];
	business_drivers?: {
		name: string;
		impact: number;
		now: number;
		then: number;
		projection: string;
		correlation: number | null;
		correlation_changes: number | null;
		months: number;
		share: number;
		why: string;
	}[];
	business_note?: string;
	driver_model?: { id: number; version_label: string } | null;
	leaderboard?: { model: string; score_val: number }[];
	reconciles: boolean;
	note: string;
	form?: string;
	global_importance: { feature: string; importance: number; method: string }[];
};

const n0 = (v: number) => fmt(v, Math.abs(v) >= 100 ? 'number' : 'number2');
const signed = (v: number) => `${v >= 0 ? '+' : '−'}${n0(Math.abs(v))}`;
const corr = (v: number | null) =>
	v === null ? 'not measurable' : `${v >= 0 ? '+' : '−'}${Math.abs(v * 100).toFixed(0)}%`;

export function DriverImpact({
	modelVersionId,
	defaultStep,
	compact = false,
	runId,
	onSwitch,
	only,
}: {
	modelVersionId: number;
	defaultStep?: number;
	compact?: boolean;
	/** explain an official run: its own data version and the refitted model */
	runId?: number;
	/** open another version of the same experiment (the one with business drivers) */
	onSwitch?: (modelVersionId: number) => void;
	/** the waterfall alone: the studio shows the relationships and the timeline in tabs of their own */
	only?: 'waterfall';
}) {
	const [allWords, setAllWords] = useState(false);
	const [step, setStep] = useState<number | undefined>(defaultStep);
	const [d, setD] = useState<Drivers | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const key = `${modelVersionId}:${step ?? ''}`;
	const [loaded, setLoaded] = useState<string | null>(null);
	useEffect(() => {
		let live = true;
		api<Drivers>(
			`/api/predict/insights/models/${modelVersionId}/drivers?${new URLSearchParams({ ...(step ? { step: String(step) } : {}), ...(runId ? { run_id: String(runId) } : {}) })}`,
		)
			.then((x) => {
				if (!live) return;
				setD(x);
				setErr(null);
				setLoaded(key);
			})
			.catch((e: Error) => {
				if (!live) return;
				setErr(plainError(e));
				setLoaded(key);
			});
		return () => {
			live = false;
		};
	}, [modelVersionId, step, key, runId]);

	if (err) return <p className={styles.muted}>Driver analysis is not available: {err}</p>;
	if (!d) return <p className={styles.muted}>Calculating the driver analysis…</p>;

	if (d.method === 'Not available for this model')
		return (
			<div
				className={styles.bdNone}
				role="note"
				style={{ flexDirection: 'column', alignItems: 'flex-start' }}
			>
				<b>Driver contributions: not available for this model</b>
				<span>{d.note}</span>
				{d.leaderboard && d.leaderboard.length > 0 && (
					<span>
						Models AutoGluon tried (its own validation score, higher is better):{' '}
						{d.leaderboard
							.map((r) => `${r.model} ${r.score_val.toFixed(3)}`)
							.join(' · ')}
					</span>
				)}
				{d.driver_model && onSwitch && (
					<button
						type="button"
						className={base.btn}
						onClick={() => onSwitch(d.driver_model!.id)}
					>
						Show the driver model ({d.driver_model.version_label})
					</button>
				)}
			</div>
		);
	// scale: from the smallest to the largest running total
	const bars: (Drivers['steps'][number] & { from: number; to: number })[] = [];
	for (const s of d.steps) {
		const from = bars.length ? bars[bars.length - 1].to : d.start.value;
		bars.push({ ...s, from, to: from + s.impact });
	}
	const all = [d.start.value, d.forecast, ...bars.flatMap((b) => [b.from, b.to])];
	const lo0 = Math.min(...all);
	const hi0 = Math.max(...all);
	const pad = (hi0 - lo0) * 0.08 || Math.abs(hi0) * 0.02 || 1;
	const lo = lo0 - pad;
	const hi = hi0 + pad;
	const x = (v: number) => ((v - lo) / (hi - lo)) * 100;
	const unit = d.unit ? ` ${d.unit}` : '';
	const gmax = Math.max(...d.global_importance.map((g) => g.importance), 1e-12);

	return (
		<div
			style={{
				display: 'flex',
				flexDirection: 'column',
				gap: 10,
				opacity: loaded === key ? 1 : 0.6,
			}}
		>
			<div className={styles.spread}>
				<span className={styles.muted}>
					<b>{monthYear(d.target_date)}</b> · {d.step} month{d.step > 1 ? 's' : ''} ahead
					· {d.engine_name}
				</span>
				{d.horizon > 1 && (
					<div className={styles.stepPick} role="radiogroup" aria-label="Months ahead">
						{Array.from({ length: d.horizon }, (_, i) => i + 1).map((k) => (
							<button
								key={k}
								type="button"
								role="radio"
								aria-checked={d.step === k}
								className={`${base.chip} ${d.step === k ? base.chip_selected : base.chip_neutral}`}
								style={{ cursor: 'pointer', border: 0 }}
								onClick={() => setStep(k)}
							>
								+{k}
							</button>
						))}
					</div>
				)}
			</div>
			{d.business_drivers && d.business_drivers.length > 0 ? (
				<section className={styles.bd} aria-label="Business drivers">
					<b className={styles.bdTitle}>Business drivers</b>
					<ul className={styles.bdList}>
						{d.business_drivers.map((b) => (
							<li key={b.name} className={styles.bdItem}>
								<div className={styles.bdHead}>
									<span className={styles.bdName}>{b.name}</span>
									<span className={styles.bdImpact}>
										{signed(b.impact)}
										{unit}
										<small>on {monthYear(d.target_date)}</small>
									</span>
								</div>
								<div className={styles.bdStats}>
									<span>
										Correlation <b>{corr(b.correlation)}</b>
									</span>
									<span>
										month-to-month <b>{corr(b.correlation_changes)}</b>
									</span>
									<span>over {b.months} months</span>
									<span>
										<b>{(b.share * 100).toFixed(0)}%</b> of what the model leans
										on
									</span>
								</div>
								<p className={styles.bdWhy}>{b.why}</p>
							</li>
						))}
					</ul>
					{d.business_note && <p className={styles.hint}>{d.business_note}</p>}
				</section>
			) : (
				!compact && (
					<div className={styles.bdNone} role="note">
						<span>
							This model uses no business drivers: only the metric’s own history and
							the season.
						</span>
						{d.driver_model && onSwitch && (
							<button
								type="button"
								className={base.btn}
								onClick={() => onSwitch(d.driver_model!.id)}
							>
								Show the driver model ({d.driver_model.version_label})
							</button>
						)}
					</div>
				)
			)}
			<div className={styles.wf} role="img" aria-label="Impact on the forecast">
				<div className={styles.wfRow}>
					<span className={styles.wfLabel}>
						{d.start.label}
						<small>starting point</small>
					</span>
					<span className={styles.wfTrack}>
						<span
							className={`${styles.wfBar} ${styles.wfTotal}`}
							style={{ left: 0, width: `${x(d.start.value)}%`, opacity: 0.35 }}
						/>
					</span>
					<span className={styles.wfVal}>
						{n0(d.start.value)}
						{unit}
					</span>
				</div>
				{bars.map((b) => (
					<div key={b.label} className={styles.wfRow}>
						<span className={styles.wfLabel}>
							{b.label}
							<small>{b.input}</small>
						</span>
						<span className={styles.wfTrack}>
							<span
								className={`${styles.wfBar} ${b.impact >= 0 ? styles.wfUp : styles.wfDown}`}
								style={{
									left: `${x(Math.min(b.from, b.to))}%`,
									width: `${Math.max(0.6, Math.abs(x(b.to) - x(b.from)))}%`,
								}}
								title={b.why ?? `${signed(b.impact)}${unit}`}
							/>
						</span>
						<span
							className={styles.wfVal}
							style={{
								color:
									b.impact >= 0 ? 'var(--ff-accent-text)' : 'var(--ff-warn-text)',
							}}
						>
							{signed(b.impact)}
						</span>
					</div>
				))}
				<div className={styles.wfRow}>
					<span className={styles.wfLabel}>
						<b>Forecast</b>
						<small>{monthYear(d.target_date)}</small>
					</span>
					<span className={styles.wfTrack}>
						<span
							className={`${styles.wfBar} ${styles.wfTotal}`}
							style={{ left: 0, width: `${x(d.forecast)}%` }}
						/>
					</span>
					<span className={styles.wfVal}>
						<b>
							{n0(d.forecast)}
							{unit}
						</b>
					</span>
				</div>
			</div>
			<p className={styles.hint} style={{ margin: 0 }}>
				{d.method}. Bars start where the previous one ended
				{d.reconciles ? '; together they add up to the forecast' : ''}. The axis is zoomed
				to the range of the values. Last actual: {n0(d.last_actual.value)}
				{unit} ({monthYear(d.last_actual.period)}).
			</p>
			{bars.some((b) => b.why) && (
				<section className={styles.words} aria-label="Each input in words">
					<b className={styles.bdTitle}>In words</b>
					<ol>
						{(allWords ? bars : bars.slice(0, 3)).map((b) => (
							<li key={b.label}>{b.why}</li>
						))}
					</ol>
					{bars.length > 3 && (
						<button
							type="button"
							className={styles.more}
							aria-expanded={allWords}
							onClick={() => setAllWords((o) => !o)}
						>
							{allWords ? 'Show the largest three' : `All ${bars.length} inputs`}
						</button>
					)}
				</section>
			)}
			{!compact && !only && d.engine === 'gbm_drivers' && (
				<DriverXY modelVersionId={modelVersionId} />
			)}
			{!compact && !only && (
				<DriverTimeline
					modelVersionId={modelVersionId}
					runId={runId}
					selectedStep={d.step}
					onPickStep={(k) => setStep(k)}
				/>
			)}
			{!compact && (
				<p className={styles.muted} style={{ margin: 0 }}>
					{d.note}
				</p>
			)}
			{!compact && d.global_importance.length > 0 && (
				<div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
					<b style={{ fontSize: '0.82rem' }}>
						Overall importance across the training data
					</b>
					{d.global_importance.map((g) => (
						<div key={g.feature} className={styles.importance}>
							<span>{g.feature}</span>
							<span>
								<span
									className={styles.impBar}
									style={{
										display: 'block',
										width: `${(g.importance / gmax) * 100}%`,
									}}
								/>
							</span>
							<span className={styles.wfVal}>
								{(
									(g.importance /
										d.global_importance.reduce((a, b) => a + b.importance, 0)) *
									100
								).toFixed(0)}
								%
							</span>
						</div>
					))}
					<span className={styles.hint}>
						Share of total importance ({d.global_importance[0].method}). It shows what
						the model relies on most, not what causes the outcome.
					</span>
				</div>
			)}
		</div>
	);
}
