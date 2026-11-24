'use client';

/* Predictive Admin V3, slice 6: "Could public data improve this forecast?" — external driver discovery for the selected
   prediction, behind the organisation's switch. Allowlisted providers only; the search runs on the providers' public
   catalogs filtered by the API (nothing typed here is sent to a provider). A proposed series is a candidate with a
   flow; it never enters a model by being proposed. Everything shown comes from the API (predict/external.py). */

import { useCallback, useEffect, useState } from 'react';
import { api } from '@/lib/predict/api';
import styles from './external.module.css';

type Provider = {
	id: string;
	name: string;
	provider: string;
	url: string;
	families: string[];
	category: string;
	licence: string;
	access: string;
	state: string;
	state_detail: string;
};
type Providers = { enabled: boolean; providers: Provider[]; privacy: string };
type Result = {
	series_id: string;
	name: string;
	description: string;
	unit: string | null;
	frequency: string;
	geography: string;
	history: string;
	latest: { period: string; value: number } | null;
	url: string;
	provider: string;
	provider_name: string;
	licence: string;
	access: string;
	matched: string[];
};
type Search = {
	results: Result[];
	providers: { id: string; state: string; detail: string; count: number }[];
};
type Step = { step: string; label: string; state: string; detail: string };
type Candidate = {
	id: number;
	provider: string;
	series_id: string;
	name: string;
	url: string;
	status: string;
	flow: Step[];
	in_model: boolean;
};

const CATS: [string, string][] = [
	['', 'All'],
	['energy', 'Energy'],
	['commodities', 'Commodities'],
	['fx', 'Exchange rates'],
	['weather', 'Weather'],
];
const STATE: Record<string, string> = {
	live: 'Live search',
	off: 'Off',
	not_configured: 'Not configured',
	no_api: 'No searchable API',
	not_built: 'Search not built',
	timeout: 'Timed out',
	error: 'Error',
};
const STEP: Record<string, string> = {
	done: 'done',
	waiting: 'waiting',
	rejected: 'rejected',
	blocked: 'stopped',
	not_built: 'not built',
};

export function ExternalDrivers({
	specId,
	canPropose,
	isAdmin,
	askReason,
	say,
}: {
	specId: number;
	canPropose: boolean;
	isAdmin: boolean;
	askReason: (t: string, o?: { hint?: string; confirm?: string }) => Promise<string>;
	say: (t: string, bad?: boolean) => void;
}) {
	const [prov, setProv] = useState<Providers | null>(null);
	const [q, setQ] = useState('');
	const [cat, setCat] = useState('');
	const [res, setRes] = useState<Search | null>(null);
	const [busy, setBusy] = useState(false);
	const [cands, setCands] = useState<Candidate[]>([]);
	const load = useCallback(() => {
		api<Providers>('/api/predict/external/providers')
			.then(setProv)
			.catch(() => setProv(null));
		api<Candidate[]>(`/api/predict/external/candidates?spec_id=${specId}`)
			.then(setCands)
			.catch(() => setCands([]));
	}, [specId]);
	useEffect(load, [load]);

	const act = async (fn: () => Promise<unknown>, ok: string) => {
		try {
			await fn();
			say(ok);
			load();
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') say((e as Error).message, true);
		}
	};
	const run = async (e?: React.FormEvent) => {
		e?.preventDefault();
		setBusy(true);
		try {
			setRes(
				await api<Search>(
					`/api/predict/external/search?${new URLSearchParams({ q, ...(cat ? { category: cat } : {}) })}`,
				),
			);
		} catch (err) {
			say((err as Error).message, true);
		} finally {
			setBusy(false);
		}
	};
	if (!prov) return null;
	const proposed = new Set(cands.map((c) => `${c.provider}:${c.series_id}`));

	return (
		<section className={styles.panel} aria-label="External driver discovery">
			<header className={styles.head}>
				<div>
					<p className={styles.eyebrow}>04 · External driver discovery</p>
					<h3 className={styles.title}>Could public data improve this forecast?</h3>
					<p className={styles.sub}>
						Search allowlisted public sources for a driver. A series you propose is a
						candidate: it needs a data owner review, a licence check, mapping and a
						backtest, and never enters a model by being proposed.
					</p>
				</div>
				{isAdmin && (
					<button
						type="button"
						className={prov.enabled ? styles.ghost : styles.primary}
						onClick={() =>
							act(
								async () =>
									api('/api/predict/external/switch', {
										method: 'PUT',
										body: {
											enabled: !prov.enabled,
											reason: await askReason(
												prov.enabled
													? 'Switch external driver discovery off'
													: 'Switch external driver discovery on',
												{
													hint: 'For your whole organisation. The reason is stored in the audit trail.',
													confirm: prov.enabled
														? 'Switch off'
														: 'Switch on',
												},
											),
										},
									}),
								prov.enabled
									? 'External discovery switched off.'
									: 'External discovery switched on.',
							)
						}
					>
						{prov.enabled ? 'Switch off' : 'Switch on'}
					</button>
				)}
			</header>
			<ul className={styles.providers} aria-label="Providers">
				{prov.providers.map((p) => (
					<li key={p.id} className={styles.provider} title={p.state_detail}>
						<a href={p.url} target="_blank" rel="noopener noreferrer">
							{p.name} ↗
						</a>
						<span className={`${styles.state} ${styles[`st_${p.state}`] ?? ''}`}>
							{STATE[p.state] ?? p.state}
						</span>
						<span className={styles.family}>{p.families.join(' · ')}</span>
					</li>
				))}
			</ul>
			{!prov.enabled ? (
				<p className={styles.note}>
					External discovery is switched off for your organisation
					{isAdmin ? '.' : '; an administrator can switch it on.'}
				</p>
			) : (
				<>
					<p className={styles.privacy}>{prov.privacy}</p>
					<form className={styles.search} onSubmit={run} role="search">
						<input
							className={styles.input}
							value={q}
							maxLength={80}
							onChange={(e) => setQ(e.target.value)}
							placeholder="e.g. temperature, US dollar, irradiance"
							aria-label="Search public sources"
						/>
						<div className={styles.cats} role="radiogroup" aria-label="Category">
							{CATS.map(([k, l]) => (
								<button
									key={k || 'all'}
									type="button"
									role="radio"
									aria-checked={cat === k}
									className={cat === k ? styles.catOn : styles.cat}
									onClick={() => setCat(k)}
								>
									{l}
								</button>
							))}
						</div>
						<button
							type="submit"
							className={styles.primary}
							disabled={busy || q.trim().length < 2}
						>
							{busy ? 'Searching…' : 'Search'}
						</button>
					</form>
					{res && (
						<>
							<p className={styles.note} role="status">
								{res.providers
									.map(
										(p) =>
											`${prov.providers.find((x) => x.id === p.id)?.name}: ${p.state === 'live' ? `${p.count} found` : p.detail}`,
									)
									.join(' · ')}
							</p>
							{res.results.length > 0 && (
								<ul className={styles.results} aria-label="Search results">
									{res.results.map((r) => {
										const key = `${r.provider}:${r.series_id}`;
										return (
											<li key={key} className={styles.result}>
												<div className={styles.rHead}>
													<strong>{r.name}</strong>
													<span className={styles.code}>
														{r.series_id}
													</span>
												</div>
												<p className={styles.desc}>{r.description}</p>
												<dl className={styles.facts}>
													<div>
														<dt>Source</dt>
														<dd>{r.provider_name}</dd>
													</div>
													<div>
														<dt>Unit</dt>
														<dd>{r.unit ?? '—'}</dd>
													</div>
													<div>
														<dt>Frequency</dt>
														<dd>{r.frequency}</dd>
													</div>
													<div>
														<dt>Area</dt>
														<dd>{r.geography}</dd>
													</div>
													<div>
														<dt>History</dt>
														<dd>{r.history}</dd>
													</div>
													<div>
														<dt>Latest</dt>
														<dd>
															{r.latest
																? `${r.latest.value.toLocaleString('en-GB', { maximumFractionDigits: 4 })} (${r.latest.period})`
																: 'per location, at mapping'}
														</dd>
													</div>
												</dl>
												<p className={styles.licence}>
													<b>Licence</b> {r.licence} <b>Access</b>{' '}
													{r.access}
												</p>
												<div className={styles.rActions}>
													<a
														href={r.url}
														target="_blank"
														rel="noopener noreferrer"
													>
														Official source ↗
													</a>
													{canPropose && (
														<button
															type="button"
															className={styles.ghost}
															disabled={proposed.has(key)}
															onClick={() =>
																act(
																	async () =>
																		api(
																			'/api/predict/external/candidates',
																			{
																				method: 'POST',
																				body: {
																					spec_id: specId,
																					provider:
																						r.provider,
																					series_id:
																						r.series_id,
																					name: r.name,
																					url: r.url,
																					reason: await askReason(
																						`Propose “${r.name}” as a candidate driver`,
																						{
																							hint: 'Why could it explain this forecast? It goes to review; it does not enter a model.',
																							confirm:
																								'Propose',
																						},
																					),
																				},
																			},
																		),
																	'Proposed as a candidate driver.',
																)
															}
														>
															{proposed.has(key)
																? 'Proposed'
																: 'Propose as candidate'}
														</button>
													)}
												</div>
											</li>
										);
									})}
								</ul>
							)}
						</>
					)}
				</>
			)}
			{cands.length > 0 && (
				<section className={styles.cands} aria-label="Candidate external drivers">
					<b className={styles.candsTitle}>Candidate drivers for this prediction</b>
					{cands.map((c) => (
						<article
							key={c.id}
							className={styles.cand}
							aria-label={`Candidate: ${c.name}`}
						>
							<div className={styles.rHead}>
								<strong>{c.name}</strong>
								<span className={styles.code}>{c.series_id}</span>
								<span className={styles.notIn}>Not in any model</span>
							</div>
							<ol className={styles.flow}>
								{c.flow.map((s) => (
									<li key={s.step} className={styles[`f_${s.state}`]}>
										<span className={styles.fLabel}>
											{s.label} <em>{STEP[s.state] ?? s.state}</em>
										</span>
										<span className={styles.fDetail}>{s.detail}</span>
										{isAdmin && s.state === 'waiting' && (
											<span className={styles.fActions}>
												{(['approve', 'reject'] as const).map((d) => (
													<button
														key={d}
														type="button"
														className={
															d === 'approve'
																? styles.primary
																: styles.ghost
														}
														onClick={() =>
															act(
																async () =>
																	api(
																		`/api/predict/external/candidates/${c.id}/decide`,
																		{
																			method: 'POST',
																			body: {
																				step: s.step,
																				decision: d,
																				reason: await askReason(
																					`${d === 'approve' ? 'Approve' : 'Reject'}: ${s.label}`,
																					{
																						confirm:
																							d ===
																							'approve'
																								? 'Approve'
																								: 'Reject',
																					},
																				),
																			},
																		},
																	),
																'Decision recorded.',
															)
														}
													>
														{d === 'approve' ? 'Approve' : 'Reject'}
													</button>
												))}
											</span>
										)}
									</li>
								))}
							</ol>
						</article>
					))}
				</section>
			)}
		</section>
	);
}
