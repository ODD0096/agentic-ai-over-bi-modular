'use client';

/* The administrator publishes an approved forecast to the organisation's people as a widget: choose the prediction,
   the widget form, the horizon, where it appears and for whom, and see a live preview of exactly what they will see.
   Only a prediction with an official (approved) forecast run can be published; publishing and withdrawing need a
   reason and are in the audit trail. */

import { useEffect, useState } from 'react';
import { fmtDate } from '@/components/packs/charts';
import shared from '@/components/packs/packs.module.css';
import { api } from '@/lib/predict/api';
import { ForecastWidget, type Kind, type WidgetData } from './ForecastWidget';
import styles from './insights.module.css';
import job from './publishJob.module.css';
import base from './predict.module.css';
import { plainError } from '@/lib/failText';

type Admin = {
	widgets: {
		id: number;
		spec: string;
		spec_id: number;
		kind: Kind;
		title: string;
		horizon: number;
		placements: string[];
		audience: string;
		status: string;
		reason: string;
		created_by: string;
		created_at: string;
		ended_reason: string | null;
	}[];
	kinds: Record<Kind, string>;
	specs: { id: number; name: string; horizon: string; has_official: boolean }[];
};
// Published forecasts appear on the Forecasts page; with Budgeting & FP&A also on Planning → Forecast, the Home
// cockpit and forecast-cycle workspaces (additive placements, spec FP&A v2.0 E1).
const PLACES = [
	['forecasts', 'Forecasts page'],
	['planning.forecast', 'Planning → Forecast'],
	['cockpit', 'Home cockpit'],
	['workspace.forecast_cycle', 'Forecast-cycle workspace'],
] as const;
// the places offered as checkboxes; the dashboards' Forecast rows come from the placement registry (API)
const PAGE_PLACES = ['forecasts', 'planning.forecast', 'cockpit', 'workspace.forecast_cycle'];
type Place = {
	id: string;
	kind: 'page' | 'dashboard_row';
	label: string;
	module_title?: string;
	dashboard_title?: string;
};
type JobStep = {
	step: string;
	label: string;
	state: 'done' | 'failed' | 'not_applicable';
	detail: string;
};
type Job = {
	id: number;
	spec_id: number;
	status: 'live' | 'needs_attention';
	steps: JobStep[];
	error: string | null;
	request: { title: string; placements: string[] };
	updated_at: string;
};
// the four widget styles of the reference, shown first in the studio
const MAIN_KINDS: Kind[] = ['kpi', 'line', 'table', 'bars'];
const KIND_LABEL: Record<Kind, string> = {
	kpi: 'Headline figure',
	line: 'Chart with bands',
	table: 'Monthly table',
	sparkline: 'Compact trend',
	bars: 'Monthly bars',
	change: 'Change',
	range: 'Expected range',
	next: 'Next three months',
};

export function WidgetStudio({
	specId,
	who,
	askReason,
	onDone,
	onError,
}: {
	/** the prediction the studio's steps follow: the widget starts from it */
	specId?: number | null;
	who: (id?: string) => string;
	askReason: (t: string, o?: { hint?: string; confirm?: string }) => Promise<string>;
	onDone: (t: string) => void;
	onError: (t: string) => void;
}) {
	const [ad, setAd] = useState<Admin | null>(null);
	const [v, setV] = useState(0);
	const [f, setF] = useState({
		spec_id: 0,
		kind: 'kpi' as Kind,
		title: '',
		horizon: 3,
		placements: ['forecasts'] as string[],
		audience: 'everyone',
	});
	const [preview, setPreview] = useState<WidgetData | null>(null);
	const [pErr, setPErr] = useState<string | null>(null);
	const [places, setPlaces] = useState<Place[]>([]);
	const [jobs, setJobs] = useState<Job[]>([]);
	const [showEnded, setShowEnded] = useState(false);
	const [moreStyles, setMoreStyles] = useState(false);
	useEffect(() => {
		api<Place[]>('/api/predict/placements')
			.then(setPlaces)
			.catch(() => setPlaces([]));
	}, []);
	useEffect(() => {
		if (!f.spec_id) return;
		api<Job[]>(`/api/predict/publish-jobs?spec_id=${f.spec_id}`)
			.then(setJobs)
			.catch(() => setJobs([]));
	}, [f.spec_id, v]);
	const placeLabel = (id: string) =>
		places.find((x) => x.id === id)?.label ?? PLACES.find((x) => x[0] === id)?.[1] ?? id;
	const rows = places.filter((x) => x.kind === 'dashboard_row');
	const rowPicked = f.placements.find((x) => x.startsWith('dashboard:')) ?? '';
	useEffect(() => {
		api<Admin>('/api/predict/insights/widgets/admin')
			.then((a) => {
				setAd(a);
				setF((x) => {
					if (x.spec_id) return x;
					const s =
						a.specs.find((s) => s.id === specId) ?? a.specs.find((s) => s.has_official);
					return s
						? {
								...x,
								spec_id: s.id,
								title: s.name,
								horizon: Math.min(3, Number(s.horizon) || 3),
							}
						: x;
				});
			})
			.catch((e: Error) => onError(e.message));
		// eslint-disable-next-line react-hooks/exhaustive-deps -- reload only when a widget changed
	}, [v]);
	useEffect(() => {
		if (!f.spec_id) return;
		let live = true;
		api<WidgetData>(
			`/api/predict/insights/widgets/preview?spec_id=${f.spec_id}&horizon=${f.horizon}`,
		)
			.then((d) => live && (setPreview(d), setPErr(null)))
			.catch((e: Error) => live && (setPreview(null), setPErr(plainError(e))));
		return () => {
			live = false;
		};
	}, [f.spec_id, f.horizon]);
	if (!ad) return <p className={styles.muted}>Loading…</p>;
	const spec = ad.specs.find((s) => s.id === f.spec_id);
	// live widgets by default (withdrawn ones on request); in the studio only the selected prediction's
	const mine = ad.widgets.filter((w) => !specId || w.spec_id === specId);
	const ended = mine.filter((w) => w.status !== 'published');
	const listed = showEnded ? mine : mine.filter((w) => w.status === 'published');
	const maxH = Number(spec?.horizon ?? 12) || 12;
	// the studio offers the reference's four styles first; the others stay one click away
	const allKinds = Object.keys(ad.kinds) as Kind[];
	const kinds =
		!specId || moreStyles
			? allKinds
			: allKinds.filter((k) => MAIN_KINDS.includes(k) || k === f.kind);
	const hiddenKinds = allKinds.length - kinds.length;
	const rowAt = rows.find((r) => r.id === rowPicked);
	const where = rowAt
		? `${rowAt.module_title} › ${rowAt.dashboard_title} › Forecast row`
		: f.placements.map(placeLabel).join(' · ') || 'Nowhere chosen yet';
	const ready: [string, boolean, string | null][] = [
		[
			'An approved forecast',
			!!spec?.has_official && !!preview,
			spec?.has_official ? null : 'none yet',
		],
		['A place to show it', f.placements.length > 0, null],
		['A title people recognise', f.title.trim().length >= 3, null],
		[
			'Who sees it',
			true,
			f.audience === 'everyone' ? 'everyone' : f.audience.replace(/_/g, ' ') + 's',
		],
		['A reason for the audit trail', false, 'asked when you publish'],
	];
	const publish = async () => {
		try {
			const reason = await askReason(
				`Publish “${f.title}” to ${f.audience === 'everyone' ? 'everyone' : f.audience.replace(/_/g, ' ') + 's'}`,
				{
					hint: 'Why should people see this forecast? The reason is stored in the audit trail.',
					confirm: 'Publish',
				},
			);
			const job = await api<Job>('/api/predict/publish-jobs', {
				method: 'POST',
				body: { ...f, reason },
			});
			if (job.status === 'live') onDone('Published and placed: every step checked.');
			else onError(`Publishing needs attention: ${job.error}`);
			setV((x) => x + 1);
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') onError((e as Error).message);
		}
	};
	const retry = async (id: number) => {
		try {
			const job = await api<Job>(`/api/predict/publish-jobs/${id}/retry`, { method: 'POST' });
			if (job.status === 'live') onDone('Published and placed: every step checked.');
			else onError(`Still needs attention: ${job.error}`);
			setV((x) => x + 1);
		} catch (e) {
			onError((e as Error).message);
		}
	};
	const unpublish = async (id: number, title: string) => {
		try {
			const reason = await askReason(`Withdraw “${title}”`, { confirm: 'Withdraw' });
			await api(`/api/predict/insights/widgets/${id}/unpublish`, {
				method: 'POST',
				body: { reason },
			});
			onDone('Widget withdrawn.');
			setV((x) => x + 1);
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') onError((e as Error).message);
		}
	};
	return (
		<div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
			<section className={shared.card} aria-label="Publish a forecast widget">
				<header className={shared.cardHead}>
					<div>
						<h2 className={shared.cardTitle}>Publish a forecast to people</h2>
						<p className={shared.cardNote}>
							Only approved forecasts can be published. People see the latest official
							run, with its interval and who authorised it.
						</p>
					</div>
				</header>
				<div className={shared.cardBody}>
					<div className={styles.studio}>
						<div
							className={base.form}
							style={{ display: 'flex', flexDirection: 'column', gap: 10 }}
						>
							{specId ? (
								<>
									<section
										className={styles.step}
										aria-label="Where should the forecast appear?"
									>
										<h3 className={styles.stepTitle}>
											<span>01</span>
											Where should the forecast appear?
										</h3>
										{specId ? (
											// in the studio the prediction is chosen in the page header: one picker, not two
											<div className={`${base.field} ${base.fieldWide}`}>
												Prediction
												<strong>
													{spec?.name ?? '—'}
													{spec && !spec.has_official
														? ' · no approved forecast yet'
														: ''}
												</strong>
											</div>
										) : (
											<label className={`${base.field} ${base.fieldWide}`}>
												Prediction
												<select
													className={base.input}
													value={f.spec_id}
													onChange={(e) => {
														const s = ad.specs.find(
															(x) => x.id === Number(e.target.value),
														);
														setF((x) => ({
															...x,
															spec_id: Number(e.target.value),
															title: s?.name ?? x.title,
															horizon: Math.min(
																x.horizon,
																Number(s?.horizon) || 12,
															),
														}));
													}}
												>
													<option value={0} disabled>
														Choose a prediction
													</option>
													{ad.specs.map((s) => (
														<option
															key={s.id}
															value={s.id}
															disabled={!s.has_official}
														>
															{s.name}
															{s.has_official
																? ''
																: ' (no approved forecast yet)'}
														</option>
													))}
												</select>
											</label>
										)}
										<fieldset style={{ border: 0, padding: 0, margin: 0 }}>
											<legend className={base.small}>Show on</legend>
											<div className={styles.row}>
												{PLACES.filter(([k]) =>
													PAGE_PLACES.includes(k),
												).map(([k, l]) => (
													<label
														key={k}
														className={styles.row}
														style={{ gap: 4, fontSize: '0.84rem' }}
													>
														<input
															type="checkbox"
															checked={f.placements.includes(k)}
															onChange={(e) =>
																setF((x) => ({
																	...x,
																	placements: e.target.checked
																		? [...x.placements, k]
																		: x.placements.filter(
																				(p) => p !== k,
																			),
																}))
															}
														/>
														{l}
													</label>
												))}
											</div>
										</fieldset>
										<label className={`${base.field} ${base.fieldWide}`}>
											On a dashboard row
											<select
												className={base.input}
												aria-label="Dashboard row"
												value={rowPicked}
												onChange={(e) =>
													setF((x) => ({
														...x,
														placements: [
															...x.placements.filter(
																(p) => !p.startsWith('dashboard:'),
															),
															...(e.target.value
																? [e.target.value]
																: []),
														],
													}))
												}
											>
												<option value="">No dashboard row</option>
												{[...new Set(rows.map((r) => r.module_title))].map(
													(mod) => (
														<optgroup key={mod} label={mod}>
															{rows
																.filter(
																	(r) => r.module_title === mod,
																)
																.map((r) => (
																	<option key={r.id} value={r.id}>
																		{r.dashboard_title} →
																		Forecast row
																	</option>
																))}
														</optgroup>
													),
												)}
											</select>
										</label>
										<label className={`${base.field} ${base.fieldWide}`}>
											Who sees it
											<select
												className={base.input}
												value={f.audience}
												onChange={(e) =>
													setF((x) => ({
														...x,
														audience: e.target.value,
													}))
												}
											>
												<option value="everyone">
													Everyone in the organisation
												</option>
												<option value="approver">Approvers</option>
												<option value="validator">Validators</option>
												<option value="model_developer">
													Model developers
												</option>
												<option value="admin">Administrators</option>
											</select>
										</label>
									</section>
									<section className={styles.step} aria-label="Widget style">
										<h3 className={styles.stepTitle}>
											<span>02</span>
											Widget style
										</h3>
										<fieldset style={{ border: 0, padding: 0, margin: 0 }}>
											<legend
												className={base.small}
												style={{ marginBottom: 6 }}
											>
												Widget
											</legend>
											<div
												className={styles.kinds}
												role="radiogroup"
												aria-label="Widget"
											>
												{kinds.map((k) => (
													<button
														key={k}
														type="button"
														role="radio"
														aria-checked={f.kind === k}
														className={`${styles.kind} ${f.kind === k ? styles.kindOn : ''}`}
														onClick={() =>
															setF((x) => ({ ...x, kind: k }))
														}
													>
														<b>{KIND_LABEL[k]}</b>
														<span className={styles.muted}>
															{ad.kinds[k]}
														</span>
													</button>
												))}
											</div>
											{specId && hiddenKinds > 0 && (
												<button
													type="button"
													className={styles.moreStyles}
													aria-expanded={moreStyles}
													onClick={() => setMoreStyles((m) => !m)}
												>
													{moreStyles
														? 'Fewer styles'
														: `More styles (${hiddenKinds})`}
												</button>
											)}
										</fieldset>
										<label className={`${base.field} ${base.fieldWide}`}>
											Title people see
											<input
												className={base.input}
												value={f.title}
												maxLength={120}
												onChange={(e) =>
													setF((x) => ({ ...x, title: e.target.value }))
												}
											/>
										</label>
										<label className={`${base.field} ${base.fieldWide}`}>
											Months ahead: {f.horizon}
											<input
												type="range"
												min={1}
												max={maxH}
												value={f.horizon}
												onChange={(e) =>
													setF((x) => ({
														...x,
														horizon: Number(e.target.value),
													}))
												}
											/>
										</label>
									</section>
									<section className={styles.step} aria-label="Ready to ship">
										<h3 className={styles.stepTitle}>
											<span>03</span>
											Ready to ship
										</h3>
										<ul className={styles.ready} aria-label="Ready to ship">
											{ready.map(([label, ok, note]) => (
												<li
													key={label}
													className={ok ? styles.readyOk : styles.readyNo}
												>
													<span aria-hidden="true">{ok ? '✓' : '○'}</span>
													<span>
														{label}
														{note ? (
															<span className={styles.muted}>
																{' '}
																· {note}
															</span>
														) : null}
													</span>
												</li>
											))}
										</ul>
										<div className={styles.row}>
											<button
												type="button"
												className={base.btnPrimary}
												disabled={
													!preview ||
													f.title.trim().length < 3 ||
													!f.placements.length
												}
												onClick={publish}
											>
												Publish and place
											</button>
											<span className={styles.hint}>
												A reason is asked before publishing.
											</span>
										</div>
									</section>
								</>
							) : (
								<>
									{specId ? (
										// in the studio the prediction is chosen in the page header: one picker, not two
										<div className={`${base.field} ${base.fieldWide}`}>
											Prediction
											<strong>
												{spec?.name ?? '—'}
												{spec && !spec.has_official
													? ' · no approved forecast yet'
													: ''}
											</strong>
										</div>
									) : (
										<label className={`${base.field} ${base.fieldWide}`}>
											Prediction
											<select
												className={base.input}
												value={f.spec_id}
												onChange={(e) => {
													const s = ad.specs.find(
														(x) => x.id === Number(e.target.value),
													);
													setF((x) => ({
														...x,
														spec_id: Number(e.target.value),
														title: s?.name ?? x.title,
														horizon: Math.min(
															x.horizon,
															Number(s?.horizon) || 12,
														),
													}));
												}}
											>
												<option value={0} disabled>
													Choose a prediction
												</option>
												{ad.specs.map((s) => (
													<option
														key={s.id}
														value={s.id}
														disabled={!s.has_official}
													>
														{s.name}
														{s.has_official
															? ''
															: ' (no approved forecast yet)'}
													</option>
												))}
											</select>
										</label>
									)}
									<fieldset style={{ border: 0, padding: 0, margin: 0 }}>
										<legend className={base.small} style={{ marginBottom: 6 }}>
											Widget
										</legend>
										<div
											className={styles.kinds}
											role="radiogroup"
											aria-label="Widget"
										>
											{kinds.map((k) => (
												<button
													key={k}
													type="button"
													role="radio"
													aria-checked={f.kind === k}
													className={`${styles.kind} ${f.kind === k ? styles.kindOn : ''}`}
													onClick={() => setF((x) => ({ ...x, kind: k }))}
												>
													<b>{KIND_LABEL[k]}</b>
													<span className={styles.muted}>
														{ad.kinds[k]}
													</span>
												</button>
											))}
										</div>
										{specId && hiddenKinds > 0 && (
											<button
												type="button"
												className={styles.moreStyles}
												aria-expanded={moreStyles}
												onClick={() => setMoreStyles((m) => !m)}
											>
												{moreStyles
													? 'Fewer styles'
													: `More styles (${hiddenKinds})`}
											</button>
										)}
									</fieldset>
									<label className={`${base.field} ${base.fieldWide}`}>
										Title people see
										<input
											className={base.input}
											value={f.title}
											maxLength={120}
											onChange={(e) =>
												setF((x) => ({ ...x, title: e.target.value }))
											}
										/>
									</label>
									<label className={`${base.field} ${base.fieldWide}`}>
										Months ahead: {f.horizon}
										<input
											type="range"
											min={1}
											max={maxH}
											value={f.horizon}
											onChange={(e) =>
												setF((x) => ({
													...x,
													horizon: Number(e.target.value),
												}))
											}
										/>
									</label>
									<fieldset style={{ border: 0, padding: 0, margin: 0 }}>
										<legend className={base.small}>Show on</legend>
										<div className={styles.row}>
											{PLACES.filter(([k]) => PAGE_PLACES.includes(k)).map(
												([k, l]) => (
													<label
														key={k}
														className={styles.row}
														style={{ gap: 4, fontSize: '0.84rem' }}
													>
														<input
															type="checkbox"
															checked={f.placements.includes(k)}
															onChange={(e) =>
																setF((x) => ({
																	...x,
																	placements: e.target.checked
																		? [...x.placements, k]
																		: x.placements.filter(
																				(p) => p !== k,
																			),
																}))
															}
														/>
														{l}
													</label>
												),
											)}
										</div>
									</fieldset>
									<label className={`${base.field} ${base.fieldWide}`}>
										On a dashboard row
										<select
											className={base.input}
											aria-label="Dashboard row"
											value={rowPicked}
											onChange={(e) =>
												setF((x) => ({
													...x,
													placements: [
														...x.placements.filter(
															(p) => !p.startsWith('dashboard:'),
														),
														...(e.target.value ? [e.target.value] : []),
													],
												}))
											}
										>
											<option value="">No dashboard row</option>
											{[...new Set(rows.map((r) => r.module_title))].map(
												(mod) => (
													<optgroup key={mod} label={mod}>
														{rows
															.filter((r) => r.module_title === mod)
															.map((r) => (
																<option key={r.id} value={r.id}>
																	{r.dashboard_title} → Forecast
																	row
																</option>
															))}
													</optgroup>
												),
											)}
										</select>
									</label>
									<label className={`${base.field} ${base.fieldWide}`}>
										Who sees it
										<select
											className={base.input}
											value={f.audience}
											onChange={(e) =>
												setF((x) => ({ ...x, audience: e.target.value }))
											}
										>
											<option value="everyone">
												Everyone in the organisation
											</option>
											<option value="approver">Approvers</option>
											<option value="validator">Validators</option>
											<option value="model_developer">
												Model developers
											</option>
											<option value="admin">Administrators</option>
										</select>
									</label>
									<div className={styles.row}>
										<button
											type="button"
											className={base.btnPrimary}
											disabled={
												!preview ||
												f.title.trim().length < 3 ||
												!f.placements.length
											}
											onClick={publish}
										>
											Publish and place
										</button>
										<span className={styles.hint}>
											A reason is asked before publishing.
										</span>
									</div>
								</>
							)}
						</div>
						{specId ? (
							<div
								className={styles.previewFrame}
								role="region"
								aria-label="Widget preview"
							>
								<span className={styles.crumbs}>{where}</span>
								<span className={styles.muted}>
									Preview: what{' '}
									{f.audience === 'everyone'
										? 'people'
										: f.audience.replace(/_/g, ' ') + 's'}{' '}
									will see on {f.placements.map(placeLabel).join(', ') || '—'}
								</span>
								<div className={styles.dashMock}>
									{preview ? (
										<div className={styles.dashSlot}>
											<ForecastWidget
												kind={f.kind}
												title={f.title || preview.name}
												d={preview}
											/>
										</div>
									) : null}
									<span className={styles.dashGhost} aria-hidden="true" />
									<span className={styles.dashGhost} aria-hidden="true" />
								</div>
								{preview ? null : (
									<p className={styles.muted}>
										{pErr ?? 'Choose a prediction with an approved forecast.'}
									</p>
								)}
							</div>
						) : (
							<div
								className={styles.previewFrame}
								role="region"
								aria-label="Widget preview"
							>
								<span className={styles.muted}>
									Preview: what{' '}
									{f.audience === 'everyone'
										? 'people'
										: f.audience.replace(/_/g, ' ') + 's'}{' '}
									will see on {f.placements.map(placeLabel).join(', ') || '—'}
								</span>
								{preview ? (
									<ForecastWidget
										kind={f.kind}
										title={f.title || preview.name}
										d={preview}
									/>
								) : (
									<p className={styles.muted}>
										{pErr ?? 'Choose a prediction with an approved forecast.'}
									</p>
								)}
							</div>
						)}
					</div>
				</div>
			</section>
			{jobs.length > 0 && (
				<section className={shared.card} aria-label="Publish jobs">
					<header className={shared.cardHead}>
						<div>
							<h2 className={shared.cardTitle}>Publish jobs</h2>
							<p className={shared.cardNote}>
								Each step is checked in order; a forecast is live only when every
								step is done.
							</p>
						</div>
					</header>
					<div className={shared.cardBody}>
						<ol className={job.list}>
							{jobs.slice(0, 3).map((j) => (
								<li
									key={j.id}
									className={job.item}
									aria-label={`Publish job ${j.id}`}
								>
									<div className={job.head}>
										<strong>{j.request.title}</strong>
										<span
											className={
												j.status === 'live' ? job.live : job.attention
											}
										>
											{j.status === 'live' ? 'Live' : 'Needs attention'}
										</span>
										<span className={styles.muted}>
											{j.request.placements.map(placeLabel).join(', ')} ·{' '}
											{fmtDate(j.updated_at)}
										</span>
										{j.status !== 'live' && (
											<button
												type="button"
												className={base.btn}
												onClick={() => retry(j.id)}
											>
												Retry
											</button>
										)}
									</div>
									<ol className={job.steps}>
										{j.steps.map((st) => (
											<li key={st.step} className={job[`s_${st.state}`]}>
												<span className={job.mark} aria-hidden="true">
													{st.state === 'done'
														? '✓'
														: st.state === 'failed'
															? '!'
															: '–'}
												</span>
												<span>
													<b>{st.label}</b>{' '}
													<span className={job.state}>
														{st.state === 'done'
															? 'done'
															: st.state === 'failed'
																? 'failed'
																: 'not applicable'}
													</span>
													<br />
													{st.detail}
												</span>
											</li>
										))}
									</ol>
								</li>
							))}
						</ol>
					</div>
				</section>
			)}
			<section className={shared.card} aria-label="Published widgets">
				<header className={shared.cardHead}>
					<div>
						<h2 className={shared.cardTitle}>Published widgets</h2>
						<p className={shared.cardNote}>
							Withdrawing keeps the record; it only stops showing the widget.
						</p>
					</div>
					{ended.length > 0 && (
						<button
							type="button"
							className={base.btn}
							aria-pressed={showEnded}
							onClick={() => setShowEnded((x) => !x)}
						>
							{showEnded ? 'Hide withdrawn' : `Show withdrawn (${ended.length})`}
						</button>
					)}
				</header>
				<div className={shared.cardBody}>
					<div className={shared.tableWrap}>
						<table className={shared.table}>
							<thead>
								<tr>
									<th>Title</th>
									<th>Prediction</th>
									<th>Widget</th>
									<th>Shown on</th>
									<th>For</th>
									<th>Published</th>
									<th>Status</th>
									<th />
								</tr>
							</thead>
							<tbody>
								{listed.map((w) => (
									<tr key={w.id}>
										<td>{w.title}</td>
										<td>{w.spec}</td>
										<td>
											{KIND_LABEL[w.kind]} · {w.horizon} mo
										</td>
										<td>{w.placements.map(placeLabel).join(', ')}</td>
										<td>{w.audience.replace(/_/g, ' ')}</td>
										<td>
											{who(w.created_by)}, {fmtDate(w.created_at)}
										</td>
										<td>
											<span
												className={`${base.chip} ${w.status === 'published' ? base.chip_approved : base.chip_neutral}`}
											>
												{w.status}
											</span>
										</td>
										<td>
											{w.status === 'published' && (
												<button
													type="button"
													className={base.btn}
													onClick={() => unpublish(w.id, w.title)}
												>
													Withdraw
												</button>
											)}
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
					{!listed.length && (
						<p className={shared.empty}>
							{ended.length
								? 'Nothing live: only withdrawn widgets.'
								: 'Nothing published yet.'}
						</p>
					)}
				</div>
			</section>
		</div>
	);
}
