'use client';

/* Settings → Dashboards: an organisation's own admin view. What kind of organisation it is (its profile: dashboards
   adapt to it), which modules it uses, which business functions each dashboard is pushed to (drafted, then published
   with a reason as a new version), which function each person works in, and the audit trail. */

import { useCallback, useEffect, useMemo, useState } from 'react';
import { useReasonDialog } from '@/components/predict/ReasonDialog';
import { getJson, sendJson } from './tiles';
import styles from './admin.module.css';
import { plainError } from '@/lib/failText';

type Fn = { id: string; label: string };
type Module = {
	id: string;
	title: string;
	functions: string[];
	description: string;
	enabled: boolean;
	dashboards: number;
};
type Dash = {
	key: string;
	title: string;
	module: string | null;
	kind: 'curated' | 'shared';
	owner?: string;
	fits_profile: boolean;
	module_enabled: boolean;
	functions: string[];
	draft: string[] | null;
	version: number;
	published_at: string | null;
	published_by_name: string | null;
};
type Person = {
	user_id: string;
	email: string | null;
	name: string | null;
	admin: boolean;
	functions: string[];
};
type Audit = {
	actor_name: string;
	action: string;
	subject: string | null;
	detail: Record<string, unknown>;
	reason: string | null;
	at: string;
};
type View = {
	organisation: string;
	profile: { entity_type?: string; sector?: string; fiscal_year_start?: number };
	entity_types: string[];
	functions: Fn[];
	modules: Module[];
	dashboards: Dash[];
	people: Person[];
	audit: Audit[];
};

const ENTITY: Record<string, string> = {
	commercial: 'Commercial company',
	government: 'Government entity',
	non_profit: 'Non-profit',
};
const MONTHS = [
	'January',
	'February',
	'March',
	'April',
	'May',
	'June',
	'July',
	'August',
	'September',
	'October',
	'November',
	'December',
];
const when = (iso: string | null) =>
	iso
		? new Date(iso).toLocaleString('en-GB', {
				day: 'numeric',
				month: 'short',
				hour: '2-digit',
				minute: '2-digit',
			})
		: '';
const same = (a: string[], b: string[]) => a.length === b.length && a.every((x) => b.includes(x));

function Chips({
	all,
	on,
	onToggle,
	disabled,
}: {
	all: Fn[];
	on: string[];
	onToggle: (id: string) => void;
	disabled?: boolean;
}) {
	return (
		<div className={styles.chips}>
			{all.map((f) => (
				<button
					key={f.id}
					type="button"
					className={on.includes(f.id) ? styles.chipOn : styles.chip}
					aria-pressed={on.includes(f.id)}
					disabled={disabled}
					onClick={() => onToggle(f.id)}
				>
					{f.label}
				</button>
			))}
		</div>
	);
}

type Part = 'organisation' | 'modules' | 'dashboards' | 'people' | 'audit';

/** The admin view of the organisation's dashboards; `parts` picks the sections a console page shows. */
export function DashboardsAdmin({
	parts = ['organisation', 'modules', 'dashboards', 'people', 'audit'],
	title = 'Dashboards',
	intro,
}: {
	parts?: Part[];
	title?: string;
	intro?: string;
}) {
	const [v, setV] = useState<View | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [note, setNote] = useState<string | null>(null);
	const [profile, setProfile] = useState<View['profile']>({});
	const [mods, setMods] = useState<string[]>([]);
	const { askReason, reasonDialog } = useReasonDialog();

	const take = useCallback((x: View) => {
		setV(x);
		setProfile(x.profile);
		setMods(x.modules.filter((m) => m.enabled).map((m) => m.id));
	}, []);
	useEffect(() => {
		getJson<View>('/api/packs/admin')
			.then(take)
			.catch((e: Error) => setError(plainError(e)));
	}, [take]);

	const run = async (fn: () => Promise<View>, done?: string) => {
		setError(null);
		try {
			take(await fn());
			if (done) {
				setNote(done);
				setTimeout(() => setNote(null), 4000);
			}
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setError((e as Error).message);
		}
	};

	const fnLabel = useMemo(
		() => Object.fromEntries((v?.functions ?? []).map((f) => [f.id, f.label])),
		[v],
	);
	if (error && !v) return <p className={styles.error}>{error}</p>;
	if (!v) return <div className={styles.skeleton} />;

	const profileChanged =
		profile.entity_type !== v.profile.entity_type ||
		(profile.sector ?? '') !== (v.profile.sector ?? '') ||
		Number(profile.fiscal_year_start ?? 1) !== Number(v.profile.fiscal_year_start ?? 1);
	const modsChanged = !same(
		mods,
		v.modules.filter((m) => m.enabled).map((m) => m.id),
	);
	const noFunction = v.people.filter((p) => !p.admin && p.functions.length === 0).length;

	return (
		<div className={styles.page}>
			<header className={styles.head}>
				<h1>{title}</h1>
				<p>
					{intro ??
						`${v.organisation}: what kind of organisation it is, the modules it uses, and which business functions see each dashboard. A change to who sees a dashboard is a draft until you publish it.`}
				</p>
			</header>
			{error && <p className={styles.error}>{error}</p>}
			{note && (
				<p className={styles.note} role="status">
					{note}
				</p>
			)}

			{parts.includes('organisation') && (
				<section className={styles.card} aria-label="Organisation">
					<h2>Organisation</h2>
					<p className={styles.muted}>
						Dashboards adapt to it, for example EBITDA is shown to commercial companies
						only.
					</p>
					<div className={styles.grid3}>
						<label className={styles.field}>
							Type
							<select
								className={styles.input}
								value={profile.entity_type ?? ''}
								onChange={(e) =>
									setProfile({ ...profile, entity_type: e.target.value })
								}
							>
								{v.entity_types.map((t) => (
									<option key={t} value={t}>
										{ENTITY[t] ?? t}
									</option>
								))}
							</select>
						</label>
						<label className={styles.field}>
							Sector
							<input
								className={styles.input}
								value={profile.sector ?? ''}
								maxLength={40}
								onChange={(e) => setProfile({ ...profile, sector: e.target.value })}
							/>
						</label>
						<label className={styles.field}>
							Fiscal year starts in
							<select
								className={styles.input}
								value={profile.fiscal_year_start ?? 1}
								onChange={(e) =>
									setProfile({
										...profile,
										fiscal_year_start: Number(e.target.value),
									})
								}
							>
								{MONTHS.map((m, i) => (
									<option key={m} value={i + 1}>
										{m}
									</option>
								))}
							</select>
						</label>
					</div>
					<div className={styles.end}>
						<button
							type="button"
							className={styles.primary}
							disabled={!profileChanged}
							onClick={() =>
								run(async () => {
									const reason = await askReason(
										'Change the organisation profile',
										{
											confirm: 'Save',
										},
									);
									return sendJson<View>('/api/packs/admin/setup', 'PUT', {
										profile,
										reason,
									});
								}, 'Profile saved.')
							}
						>
							Save profile
						</button>
					</div>
				</section>
			)}

			{parts.includes('modules') && (
				<section className={styles.card} aria-label="Modules">
					<h2>Modules</h2>
					<p className={styles.muted}>
						A module is a business function’s set of dashboards, the same for every
						organisation.
					</p>
					<ul className={styles.modules}>
						{v.modules.map((m) => (
							<li key={m.id} className={styles.module}>
								<label className={styles.switchRow}>
									<input
										type="checkbox"
										checked={mods.includes(m.id)}
										onChange={(e) =>
											setMods((x) =>
												e.target.checked
													? [...x, m.id]
													: x.filter((i) => i !== m.id),
											)
										}
									/>
									<span>
										<b>{m.title}</b>
										<small>{m.description}</small>
										<small className={styles.muted}>
											For {m.functions.map((f) => fnLabel[f] ?? f).join(', ')}{' '}
											·{' '}
											{m.dashboards
												? `${m.dashboards} dashboard${m.dashboards > 1 ? 's' : ''}`
												: 'no dashboards set up yet'}
										</small>
									</span>
								</label>
							</li>
						))}
					</ul>
					<div className={styles.end}>
						<button
							type="button"
							className={styles.primary}
							disabled={!modsChanged || mods.length === 0}
							onClick={() =>
								run(async () => {
									const reason = await askReason('Change the modules', {
										confirm: 'Save',
									});
									return sendJson<View>('/api/packs/admin/setup', 'PUT', {
										modules: mods,
										reason,
									});
								}, 'Modules saved.')
							}
						>
							Save modules
						</button>
					</div>
				</section>
			)}

			{parts.includes('dashboards') && (
				<section className={styles.card} aria-label="Who sees which dashboard">
					<h2>Who sees which dashboard</h2>
					<p className={styles.muted}>
						Until you publish, a dashboard is seen by the functions its module serves; a
						dashboard someone shared is seen by everyone. Administrators see all.
					</p>
					<ul className={styles.rows}>
						{v.dashboards.map((d) => {
							const shown = d.draft ?? d.functions;
							const pending = d.draft !== null && !same(d.draft, d.functions);
							const hidden = !d.module_enabled
								? 'module switched off'
								: !d.fits_profile
									? 'not for this type of organisation'
									: null;
							return (
								<li key={d.key} className={styles.row}>
									<div className={styles.rowHead}>
										<span>
											<b>
												{d.title}{' '}
												<a
													className={styles.preview}
													href={
														d.kind === 'shared'
															? `/dashboards/${d.key.replace('mine:', 'mine/')}`
															: `/dashboards/${d.key}`
													}
													target="_blank"
													rel="noreferrer"
												>
													Preview ↗
												</a>
											</b>
											<small className={styles.muted}>
												{d.kind === 'shared'
													? `Shared by ${d.owner}`
													: (v.modules.find((m) => m.id === d.module)
															?.title ?? 'No module')}
												{hidden ? ` · hidden: ${hidden}` : ''}
											</small>
										</span>
										<span className={styles.status}>
											{d.version > 0
												? `Published v${d.version}${d.published_by_name ? ` by ${d.published_by_name}` : ''} · ${when(d.published_at)}`
												: d.kind === 'shared'
													? 'Everyone (not pushed yet)'
													: 'Default: functions of its module'}
											{pending && <em className={styles.draft}>Draft</em>}
										</span>
									</div>
									<Chips
										all={v.functions}
										on={shown}
										disabled={!!hidden}
										onToggle={(id) =>
											run(() =>
												sendJson<View>(
													`/api/packs/admin/dashboards/${encodeURIComponent(d.key)}`,
													'PUT',
													{
														functions: shown.includes(id)
															? shown.filter((x) => x !== id)
															: [...shown, id],
													},
												),
											)
										}
									/>
									{pending && (
										<div className={styles.end}>
											<button
												type="button"
												className={styles.ghost}
												onClick={() =>
													run(() =>
														sendJson<View>(
															`/api/packs/admin/dashboards/${encodeURIComponent(d.key)}`,
															'PUT',
															{
																functions: d.functions,
															},
														),
													)
												}
											>
												Undo draft
											</button>
											<button
												type="button"
												className={styles.primary}
												onClick={() =>
													run(async () => {
														const reason = await askReason(
															`Publish “${d.title}”`,
															{
																hint: `People in ${(d.draft ?? []).map((f) => fnLabel[f] ?? f).join(', ') || 'no function'} will see it. The reason is stored with your name.`,
																confirm: 'Publish',
															},
														);
														return sendJson<View>(
															`/api/packs/admin/dashboards/${encodeURIComponent(d.key)}/publish`,
															'POST',
															{ reason },
														);
													}, `“${d.title}” published.`)
												}
											>
												Publish
											</button>
										</div>
									)}
								</li>
							);
						})}
					</ul>
				</section>
			)}

			{parts.includes('people') && (
				<section className={styles.card} aria-label="People">
					<h2>People and their business function</h2>
					<p className={styles.muted}>
						{noFunction > 0
							? `${noFunction} ${noFunction === 1 ? 'person has' : 'people have'} no function yet and see every dashboard.`
							: 'Everyone sees the dashboards pushed to their function.'}
					</p>
					<ul className={styles.rows}>
						{v.people.map((p) => (
							<li key={p.user_id} className={styles.row}>
								<div className={styles.rowHead}>
									<span>
										<b>{p.name || p.email || 'Unnamed account'}</b>
										<small className={styles.muted}>
											{p.email}
											{p.admin ? ' · administrator, sees all' : ''}
										</small>
									</span>
								</div>
								<Chips
									all={v.functions}
									on={p.functions}
									onToggle={(id) =>
										run(() =>
											sendJson<View>(
												`/api/packs/admin/people/${encodeURIComponent(p.user_id)}`,
												'PUT',
												{
													functions: p.functions.includes(id)
														? p.functions.filter((x) => x !== id)
														: [...p.functions, id],
												},
											),
										)
									}
								/>
							</li>
						))}
					</ul>
				</section>
			)}

			{parts.includes('audit') && (
				<section className={styles.card} aria-label="Audit trail">
					<h2>Audit trail</h2>
					{v.audit.length === 0 ? (
						<p className={styles.muted}>No changes yet.</p>
					) : (
						<ul className={styles.audit}>
							{v.audit.map((a, i) => (
								<li key={i}>
									<span className={styles.muted}>{when(a.at)}</span>{' '}
									<b>{a.actor_name}</b>{' '}
									{a.action.startsWith('data_') &&
									typeof a.detail.text === 'string'
										? a.detail.text
										: a.action === 'dashboard_published'
											? `published ${v.dashboards.find((d) => d.key === a.subject)?.title ?? a.subject} for ${((a.detail.functions as string[]) ?? []).map((f) => fnLabel[f] ?? f).join(', ') || 'no function'}`
											: a.action === 'person_functions'
												? `set the function of ${v.people.find((p) => p.user_id === a.subject)?.name ?? v.people.find((p) => p.user_id === a.subject)?.email ?? 'a person'} to ${((a.detail.functions as string[]) ?? []).map((f) => fnLabel[f] ?? f).join(', ') || 'none'}`
												: 'changed the organisation’s modules or profile'}
									{a.reason ? (
										<span className={styles.muted}> · “{a.reason}”</span>
									) : null}
								</li>
							))}
						</ul>
					)}
				</section>
			)}
			{reasonDialog}
		</div>
	);
}
