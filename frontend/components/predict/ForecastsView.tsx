'use client';

/* The Forecast Explorer for business users: what is likely to happen, why the model thinks so, how reliable it is
   and what to do next. Only approved forecasts are shown as approved; exploratory ones (visible to the model team)
   carry a clear label. Every figure is a stored row of a forecast run or of the model's training data. */

import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { fmt, fmtDate, monthYear, type Fmt } from '@components/packs/charts';
import shared from '@components/packs/packs.module.css';
import { PageHeader } from '@components/work/ui';
import { api } from '@lib/predict/api';
import { ForecastChart, type FValue, type Point } from './ForecastChart';
import { DriversTab } from './DriversTab';
import styles from './predict.module.css';
import { plainError } from '@lib/failText';

type CatalogItem = {
	id: number;
	name: string;
	purpose: string;
	horizon_months: number;
	unit: string;
	status: 'approved' | 'exploratory' | 'not run';
	last_update: string | null;
	as_of: string | null;
	version: string | null;
	last_review: string | null;
	in_production: boolean;
	tier: number;
};
type Explorer = {
	spec: {
		id: number;
		name: string;
		definition: string;
		unit: string;
		horizon_months: number;
		tier: number;
		owner: string;
		purpose: string;
	};
	status: 'approved' | 'exploratory' | 'none';
	run: {
		id: number;
		model_version_id: number;
		prediction_as_of: string;
		official: boolean;
		version_label: string;
		created_at: string;
		data_version: string;
		publication_status?: 'pending' | 'failed' | 'published' | null;
		publication_error?: string | null;
	} | null;
	values: FValue[];
	history: Point[];
	model: {
		version: string;
		engine: string;
		form: string;
		rolling: Record<string, number | null>;
		holdout: Record<string, number | null>;
		acceptance: {
			criteria: {
				criterion: string;
				required: number | null;
				observed: number | null;
				pass: boolean;
			}[];
			all_pass: boolean;
		} | null;
		trained_on: string;
		created_at: string;
	} | null;
	drivers: { feature: string; importance: number; method: string; note: string }[];
	deployment: { authorized_by: string; at: string; expires_at: string; reason: string } | null;
	can_run_official: boolean;
};
const PUBLICATION: Record<string, string> = {
	published: 'Published to your warehouse',
	pending: 'Waiting to be published to your warehouse',
	failed: 'Publishing to your warehouse failed; it is retried',
};
type Overview = { roles: string[]; people: { user_id: string; email: string }[] };

export const unitFmt = (unit: string | undefined): Fmt =>
	/usd|\$|currenc|eur|aed|sar/i.test(unit ?? '') ? 'money' : 'number';
const ENGINE: Record<string, string> = {
	gbm_lags: 'Lag-feature gradient boosting',
	auto_ets: 'AutoETS',
	auto_arima: 'AutoARIMA',
	auto_theta: 'AutoTheta',
	naive: 'Naive',
	seasonal_naive: 'Seasonal naive',
};
const pct = (v: number | null | undefined) =>
	v === null || v === undefined ? '—' : `${(v * 100).toFixed(1)}%`;

export function ForecastsView() {
	const router = useRouter();
	const pathname = usePathname();
	const params = useSearchParams();
	const [items, setItems] = useState<CatalogItem[] | null>(null);
	const [data, setData] = useState<Explorer | null>(null);
	const [ov, setOv] = useState<Overview | null>(null);
	const [error, setError] = useState<string | null>(null);
	const selected = Number(params.get('p') ?? 0) || items?.[0]?.id;
	const tab = params.get('tab') ?? 'forecast';
	const [horizon, setHorizon] = useState<number | null>(null);
	// the forecast month explained in the Drivers tab, per forecast run: kept while switching Forecast, Drivers and Model
	const [explainMonth, setExplainMonth] = useState<Record<number, string>>({});
	const [running, setRunning] = useState(false);
	const [reload, setReload] = useState(0);

	useEffect(() => {
		api<CatalogItem[]>('/api/predict/forecasts')
			.then(setItems)
			.catch((e: Error) => setError(plainError(e)));
		api<Overview>('/api/predict/overview')
			.then(setOv)
			.catch(() => setOv(null));
	}, []);
	useEffect(() => {
		if (!selected) return;
		let live = true;
		api<Explorer>(`/api/predict/forecasts/${selected}`)
			.then((d) => live && setData(d))
			.catch((e: Error) => live && setError(plainError(e)));
		return () => {
			live = false;
		};
	}, [selected, reload]);

	// the official run from the version in production; the API checks the role again and records who ran it
	const runOfficial = async () => {
		if (!data) return;
		setRunning(true);
		setError(null);
		try {
			await api(`/api/predict/specs/${data.spec.id}/forecast`, {
				method: 'POST',
				body: {},
			});
			setReload((n) => n + 1);
		} catch (e) {
			setError(plainError(e as Error));
		} finally {
			setRunning(false);
		}
	};

	const go = (k: string, v: string) => {
		const q = new URLSearchParams(params.toString());
		q.set(k, v);
		router.replace(`${pathname}?${q}`, { scroll: false });
	};
	const who = (id?: string) => ov?.people.find((p) => p.user_id === id)?.email ?? id ?? '—';
	const f = unitFmt(data?.spec.unit);
	const h = Math.min(horizon ?? data?.spec.horizon_months ?? 3, data?.values.length ?? 0);
	const shown = useMemo(() => data?.values.slice(0, h) ?? [], [data, h]);
	const end = shown[shown.length - 1];
	const lastActual = data?.history[data.history.length - 1];
	const insider = !!ov?.roles.some((r) =>
		['admin', 'model_developer', 'validator', 'approver'].includes(r),
	);

	return (
		<div className={shared.page}>
			<div className={shared.inner}>
				<PageHeader
					title="Forecasts"
					sub="Approved predictions for your organisation: what is likely, why, how reliable, and what to do next."
				/>
				{error && <p className={shared.error}>{error}</p>}
				{items && items.length === 0 ? (
					// a real empty state with the one action this seat can take (audit S2): the model team sets a
					// forecast up; everyone else reads their dashboards until one is approved
					<div className="flex flex-col items-center justify-center gap-3 rounded-[28px] border border-[var(--ff-border)] bg-[var(--ff-glass)] px-6 py-12 text-center">
						<h2 className="m-0 text-xl font-normal tracking-[-0.02em]">
							No forecasts yet
						</h2>
						<p className="m-0 max-w-[52ch] text-sm text-[var(--ff-fg-muted)]">
							{insider
								? 'Set up a forecast, validate it and approve it: it shows here for everyone in your organisation.'
								: 'When your model team approves a forecast, it shows here with its drivers and how reliable it is.'}
						</p>
						{insider ? (
							<Link href="/models" className={styles.btnPrimary}>
								Set up a forecast
							</Link>
						) : (
							<Link href="/dashboards" className={styles.btnPrimary}>
								Open your dashboards
							</Link>
						)}
					</div>
				) : null}
				<div className={styles.layout} hidden={!!items && items.length === 0}>
					<nav className={styles.list} aria-label="Forecast catalog">
						{items?.map((it) => (
							<button
								key={it.id}
								type="button"
								className={it.id === selected ? styles.itemOn : styles.item}
								onClick={() => go('p', String(it.id))}
								aria-current={it.id === selected ? 'true' : undefined}
							>
								<span className={styles.itemName}>{it.name}</span>
								<span className={styles.itemMeta}>
									{it.horizon_months} months ahead · {it.version ?? 'no run'}
									{it.as_of ? ` · data to ${monthYear(it.as_of)}` : ''}
								</span>
								{it.last_review && (
									<span className={styles.itemMeta}>
										Last model review {fmtDate(it.last_review)}
									</span>
								)}
							</button>
						))}
					</nav>
					{data && (
						<section className={styles.panel} aria-label={data.spec.name}>
							<div className={shared.top}>
								<div className={shared.titleBlock}>
									<h2 className={shared.cardTitle} style={{ fontSize: '1.4rem' }}>
										{data.spec.name}
									</h2>
									<p className={shared.subline}>{data.spec.definition}</p>
								</div>
								<div
									className={shared.pills}
									role="radiogroup"
									aria-label="Forecast horizon"
								>
									{[3, 6, 12].map((m) => (
										<button
											key={m}
											type="button"
											role="radio"
											aria-checked={h === m}
											disabled={m > (data.values.length || 0)}
											title={
												m > data.values.length
													? `Approved for ${data.spec.horizon_months} months ahead`
													: undefined
											}
											className={h === m ? shared.pillOn : shared.pill}
											onClick={() => setHorizon(m)}
										>
											{m} months
										</button>
									))}
								</div>
							</div>
							{(data.can_run_official || data.run?.official) && (
								<div className="flex flex-wrap items-center justify-between gap-3">
									<p className="m-0 text-sm text-[var(--ff-fg-muted)]">
										{data.run?.official
											? `Official run ${data.run.id} of ${fmtDate(data.run.created_at)} · ${
													PUBLICATION[
														data.run.publication_status ?? ''
													] ?? 'Publication not recorded'
												}`
											: 'No official run yet from the version in production.'}
									</p>
									{data.can_run_official && (
										<button
											type="button"
											className={styles.btnPrimary}
											disabled={running}
											onClick={runOfficial}
										>
											{running
												? 'Running the forecast…'
												: 'Run the official forecast'}
										</button>
									)}
								</div>
							)}
							{data.status === 'exploratory' && (
								<p className={styles.warnBox}>
									Exploratory forecast: this version has not been independently
									validated or approved for production. Do not use it for
									decisions.
								</p>
							)}
							{end && lastActual && (
								<section className={shared.kpis} aria-label="Forecast summary">
									<div className={shared.kpi}>
										<span className={shared.kpiLabel}>
											Expected, {fmtDate(end.target_date)}
										</span>
										<span className={shared.kpiVal}>
											{fmt(end.predicted_value, f)}
										</span>
										<span className={shared.kpiSub}>{data.spec.unit}</span>
									</div>
									<div className={shared.kpi}>
										<span className={shared.kpiLabel}>80% interval</span>
										<span
											className={shared.kpiVal}
											style={{ fontSize: '1.2rem' }}
										>
											{fmt(end.lower_80, f)} – {fmt(end.upper_80, f)}
										</span>
										<span className={shared.kpiSub}>
											held {pct(data.model?.rolling.coverage80)} of outcomes
											in backtests
										</span>
									</div>
									<div className={shared.kpi}>
										<span className={shared.kpiLabel}>
											Latest actual,{' '}
											{fmtDate(lastActual.period).replace(/^1 /, '')}
										</span>
										<span className={shared.kpiVal}>
											{fmt(lastActual.value, f)}
										</span>
										<span className={shared.kpiSub}>
											forecast − actual:{' '}
											{fmt(end.predicted_value - lastActual.value, f)} (
											{(
												((end.predicted_value - lastActual.value) /
													Math.abs(lastActual.value || 1)) *
												100
											).toFixed(1)}
											%)
										</span>
									</div>
									<div className={shared.kpi}>
										<span className={shared.kpiLabel}>Status</span>
										<span
											className={shared.kpiVal}
											style={{ textTransform: 'capitalize' }}
										>
											{data.status}
										</span>
										<span className={shared.kpiSub}>
											{data.model?.version} ·{' '}
											{data.deployment
												? `authorised by ${who(data.deployment.authorized_by)}`
												: 'not in production'}
										</span>
									</div>
								</section>
							)}
							<nav className={shared.tabs} aria-label="Forecast views">
								{[
									['forecast', 'Forecast'],
									['drivers', 'Drivers'],
									['model', 'Model'],
								].map(([k, l]) => (
									<button
										key={k}
										type="button"
										className={tab === k ? shared.tabOn : shared.tab}
										onClick={() => go('tab', k)}
										aria-current={tab === k ? 'page' : undefined}
									>
										{l}
									</button>
								))}
							</nav>
							{tab === 'forecast' && (
								<section className={shared.card}>
									<ForecastChart history={data.history} values={shown} f={f} />
									{end && lastActual && (
										<p className={styles.interpret}>
											For <b>{fmtDate(end.target_date)}</b> the model expects{' '}
											<b>{fmt(end.predicted_value, f)}</b>{' '}
											{data.spec.unit !== 'USD' ? data.spec.unit : ''},
											against {fmt(lastActual.value, f)} in the latest month.
											In about 8 of 10 cases the outcome should fall between{' '}
											<b>{fmt(end.lower_80, f)}</b> and{' '}
											<b>{fmt(end.upper_80, f)}</b>; in backtests this
											interval held {pct(data.model?.rolling.coverage80)} of
											outcomes, so read it as a range, not a promise.
										</p>
									)}
									<footer className={shared.cardFoot}>
										<span className={shared.sources}>
											Data to{' '}
											{data.run ? monthYear(data.run.prediction_as_of) : '—'}{' '}
											· model {data.model?.version}
										</span>
										<span className={styles.actions}>
											<Link
												className={shared.ask}
												href={`/chat?ask=${encodeURIComponent(`Explain the ${data.spec.name.toLowerCase()}: what it expects for the next ${h} months against recent actuals, and what could change it.`)}`}
											>
												Ask in chat →
											</Link>
											{insider && data.model && (
												<Link
													className={shared.ask}
													href={`/models?tab=governance&spec=${data.spec.id}`}
												>
													Model passport →
												</Link>
											)}
										</span>
									</footer>
								</section>
							)}
							{tab === 'drivers' && (
								<section aria-label="Drivers">
									{data.run?.id ? (
										<DriversTab
											key={data.run.id}
											runId={data.run.id}
											month={explainMonth[data.run.id] ?? null}
											onMonth={(m) =>
												setExplainMonth((x) => ({
													...x,
													[data.run!.id]: m,
												}))
											}
										/>
									) : (
										<p className={shared.empty}>No forecast run yet.</p>
									)}
								</section>
							)}
							{tab === 'model' && data.model && (
								<section className={shared.card}>
									<h3 className={shared.cardTitle}>
										{ENGINE[data.model.engine] ?? data.model.engine} ·{' '}
										{data.model.version}
									</h3>
									<dl className={styles.kv}>
										<dt>Purpose</dt>
										<dd>{data.spec.purpose}</dd>
										<dt>Business owner</dt>
										<dd>{data.spec.owner}</dd>
										<dt>Risk tier</dt>
										<dd>Tier {data.spec.tier}</dd>
										<dt>Rolling backtest</dt>
										<dd>
											WAPE {pct(data.model.rolling.wape)} · bias{' '}
											{pct(data.model.rolling.bias)} · 80% coverage{' '}
											{pct(data.model.rolling.coverage80)} · 95% coverage{' '}
											{pct(data.model.rolling.coverage95)}
										</dd>
										<dt>Holdout</dt>
										<dd>
											WAPE {pct(data.model.holdout.wape)} (last horizon, used
											once)
										</dd>
										<dt>Trained on</dt>
										<dd>dataset {data.model.trained_on}</dd>
										{data.deployment && (
											<>
												<dt>In production since</dt>
												<dd>
													{fmtDate(data.deployment.at)} · approval expires{' '}
													{fmtDate(data.deployment.expires_at)} · “
													{data.deployment.reason}”
												</dd>
											</>
										)}
									</dl>
									{data.model.acceptance && (
										<ul className={styles.checklist} style={{ marginTop: 10 }}>
											{data.model.acceptance.criteria.map((c) => (
												<li key={c.criterion} className={styles.checkRow}>
													<span>
														{c.criterion}
														<br />
														<span className={styles.small}>
															observed{' '}
															{c.observed === null
																? '—'
																: c.criterion.includes('WAPE') ||
																	  c.criterion.includes(
																			'bias',
																	  ) ||
																	  c.criterion.includes(
																			'interval',
																	  )
																	? pct(c.observed)
																	: c.observed}
														</span>
													</span>
													<span
														className={`${styles.chip} ${styles[c.pass ? 'chip_pass' : 'chip_fail']}`}
													>
														{c.pass ? 'met' : 'not met'}
													</span>
												</li>
											))}
										</ul>
									)}
								</section>
							)}
						</section>
					)}
				</div>
			</div>
		</div>
	);
}
