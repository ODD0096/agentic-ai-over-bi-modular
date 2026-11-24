'use client';

/* 02 Configure for a scan result, as in the reference (owner, 19 Nov 2026: "delete the pop-ups, keep the one from the
   HTML"): no wizard and no details sheet. The chosen opportunity opens here with its business setup to fill in —
   prediction, business unit, the one business owner, horizon, purpose — the organisation's quality policy it starts
   from, and on the right its forecast profile: the measured history and the pre-test on your data.

   "Save & test model" does what the API allows this person, in order: create the specification (a draft), approve it
   with a reason when they are an administrator, and start the experiment; then the studio moves to Test & drivers.
   Someone who may not approve leaves it waiting for an administrator. Dismiss asks a reason. Every rule stays in the
   API (owner required, the screening rule, separation of duties); nothing is decided here. */

import { useEffect, useMemo, useState } from 'react';
import { api } from '@/lib/predict/api';
import { prettySource } from '@/lib/predict/format';
import { ENGINE_NAMES, PretestLine, type CandidateLike } from './CandidateCards';
import styles from './setup.module.css';
import { plainError } from '@/lib/failText';

type Person = { user_id: string; email: string; roles: string[] };
type Engine = { id: string; baseline: boolean; available: boolean };
type Policy = { policy: Record<string, number | undefined> };
type Spec = { id: number; status: string };
type Driver = {
	label: string;
	table: string;
	date_column: string;
	measure_column: string | null;
	aggregation: string;
	per_day: boolean;
	semantics: string;
};
type Suggestion = Driver & { correlation: number };

const pct = (v: unknown, d = 0) => (typeof v === 'number' ? `${(v * 100).toFixed(d)}%` : '—');
const nameOf = (email: string) =>
	email
		.split('@')[0]
		.split(/[._-]+/)
		.filter(Boolean)
		.map((w) => w.charAt(0).toUpperCase() + w.slice(1))
		.join(' ');

// the horizon the history can be tested on (the same rule the API uses for rolling origins and a holdout)
const testable = (n: number) =>
	n ? Math.max(1, Math.floor((n - Math.max(8, Math.min(24, Math.floor(n / 2)))) / 2)) : 24;

export function ConfigureForm({
	candidateId,
	people,
	engines,
	units,
	canApprove,
	askReason,
	onSaved,
	onDismissed,
	say,
}: {
	candidateId: number;
	people: Person[];
	engines: Engine[];
	units: string[];
	/** an administrator: approves the specification and starts the experiment in the same action */
	canApprove: boolean;
	askReason: (title: string, o?: { hint?: string; confirm?: string }) => Promise<string>;
	/** the specification exists; `tested` when its experiment started */
	onSaved: (specId: number, tested: boolean) => void;
	onDismissed: () => void;
	say: (text: string, bad?: boolean) => void;
}) {
	const [c, setC] = useState<CandidateLike | null>(null);
	const [policy, setPolicy] = useState<Policy['policy'] | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	// measures from other sources that move with this one (API), and the ones ticked as drivers
	const [suggestions, setSuggestions] = useState<Suggestion[] | null>(null);
	const [drivers, setDrivers] = useState<Driver[]>([]);
	useEffect(() => {
		let live = true;
		api<{ drivers: Suggestion[] }>(
			`/api/predict/insights/candidates/${candidateId}/driver-suggestions`,
		)
			.then((x) => live && setSuggestions(x.drivers))
			.catch(() => live && setSuggestions([]));
		return () => {
			live = false;
		};
	}, [candidateId]);
	const [f, setF] = useState({
		name: '',
		business_unit: '',
		business_owner_user_id: '',
		horizon_months: 6,
		purpose: '',
		business_definition: '',
		approval_tier: 2 as 1 | 2 | 3,
	});
	useEffect(() => {
		let live = true;
		Promise.all([
			api<{ candidate: CandidateLike }>(`/api/predict/insights/wizards/${candidateId}`),
			api<Policy>('/api/predict/policy'),
		])
			.then(([{ candidate }, pol]) => {
				if (!live) return;
				setC(candidate);
				setPolicy(pol.policy);
				const n = Number(candidate.feasibility.periods ?? 0);
				setF({
					name:
						candidate.name
							.replace(/^Monthly /, '')
							.replace(/^./, (m) => m.toUpperCase()) + ' forecast',
					business_unit: units[0] ?? 'Company-wide',
					business_owner_user_id: '',
					horizon_months: Math.min(
						Number(candidate.proposal.horizon_months ?? 6),
						testable(n),
					),
					purpose: '',
					business_definition: candidate.business_definition,
					approval_tier: candidate.proposal.risk_class === 'high' ? 3 : 2,
				});
			})
			.catch((e: Error) => live && setErr(plainError(e)));
		return () => {
			live = false;
		};
		// once per opportunity: the unit list is a new array on every render of the studio
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [candidateId]);
	const history = Number(c?.feasibility.periods ?? 0);
	const maxH = testable(history);
	const ready =
		f.name.trim().length > 2 && f.purpose.trim().length > 2 && !!f.business_owner_user_id;
	const owner = people.find((p) => p.user_id === f.business_owner_user_id);
	const unitList = useMemo(
		() => [...new Set([...(units.length ? units : []), 'Company-wide'])],
		[units],
	);

	const save = async () => {
		if (!c) return;
		setBusy(true);
		try {
			const body = {
				...f,
				candidate_id: c.id,
				engines: engines.filter((e) => !e.baseline && e.available).map((e) => e.id),
				drivers,
			};
			let spec: Spec;
			// the scan already says when the API will want a reason to build (below the screening rule or the
			// pre-test criteria): asked first, so the save is not refused
			const why =
				c.feasibility_status !== 'feasible'
					? typeof c.feasibility.recommendation === 'string'
						? c.feasibility.recommendation
						: 'This opportunity is below the screening rule or the pre-test criteria.'
					: null;
			const first = why
				? {
						...body,
						override_reason: await askReason(
							'A reason is needed to build this forecast',
							{
								hint: why,
								confirm: 'Save with this reason',
							},
						),
					}
				: body;
			try {
				spec = await api<Spec>('/api/predict/specs', { method: 'POST', body: first });
			} catch (e) {
				if (why) throw e;
				// below the screening rule or the pre-test criteria: the API asks a written reason, asked here and sent again
				if (!/reason/i.test((e as Error).message)) throw e;
				const reason = await askReason('A reason is needed to build this forecast', {
					hint: (e as Error).message,
					confirm: 'Save with this reason',
				});
				spec = await api<Spec>('/api/predict/specs', {
					method: 'POST',
					body: { ...body, override_reason: reason },
				});
			}
			if (!canApprove) {
				say('Saved. An administrator approves the specification before it is tested.');
				onSaved(spec.id, false);
				return;
			}
			const reason = await askReason(`Approve “${f.name}” and test it`, {
				hint: 'The target, horizon, owner and criteria are agreed. Stored in the audit trail.',
				confirm: 'Approve and test',
			});
			await api(`/api/predict/specs/${spec.id}/approve`, {
				method: 'POST',
				body: { reason },
			});
			await api(`/api/predict/specs/${spec.id}/experiments`, { method: 'POST' });
			say('Specification approved; the models are being tested.');
			onSaved(spec.id, true);
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') say((e as Error).message, true);
		} finally {
			setBusy(false);
		}
	};
	const dismiss = async () => {
		if (!c) return;
		try {
			const reason = await askReason(`Dismiss “${c.name}”`, { confirm: 'Dismiss' });
			await api(`/api/predict/candidates/${c.id}/dismiss`, {
				method: 'POST',
				body: { reason },
			});
			say('Opportunity dismissed.');
			onDismissed();
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') say((e as Error).message, true);
		}
	};

	if (err) return <p className={styles.sub}>{err}</p>;
	if (!c) return <p className={styles.sub}>Loading the opportunity…</p>;
	const pt = c.feasibility.pretest as
		| {
				models?: { engine: string; wape: number | null; passes: boolean }[];
				baseline?: string;
				baseline_wape?: number;
		  }
		| undefined;
	return (
		<form
			id="configure-form"
			className={styles.grid}
			onSubmit={(e) => {
				e.preventDefault();
				if (ready && !busy) void save();
			}}
		>
			<div className={styles.main}>
				<section className={styles.card} aria-label="Business setup">
					<header className={styles.head}>
						<div>
							<h3 className={styles.title}>01 — Business setup</h3>
							<p className={styles.sub}>
								Who benefits from this forecast and who is responsible for its use?
							</p>
						</div>
						<span className={owner ? styles.ok : styles.warn}>
							{owner ? 'Owner selected' : 'Owner required'}
						</span>
					</header>
					<div className={styles.form}>
						<label className={styles.field}>
							<span>Prediction</span>
							<input
								className={styles.input}
								value={f.name}
								maxLength={120}
								onChange={(e) => setF((x) => ({ ...x, name: e.target.value }))}
							/>
						</label>
						<label className={styles.field}>
							<span>Business unit</span>
							<select
								className={styles.input}
								value={f.business_unit}
								onChange={(e) =>
									setF((x) => ({ ...x, business_unit: e.target.value }))
								}
							>
								{unitList.map((u) => (
									<option key={u}>{u}</option>
								))}
							</select>
						</label>
						<label className={styles.field}>
							<span>Business owner *</span>
							<select
								className={styles.input}
								required
								value={f.business_owner_user_id}
								onChange={(e) =>
									setF((x) => ({ ...x, business_owner_user_id: e.target.value }))
								}
							>
								<option value="">Choose the business owner</option>
								{people.map((p) => (
									<option key={p.user_id} value={p.user_id}>
										{nameOf(p.email)}
									</option>
								))}
							</select>
							<span className={styles.hint}>
								Accountable for purpose, suitability and ongoing review
							</span>
						</label>
						<label className={styles.field}>
							<span>Forecast horizon</span>
							<select
								className={styles.input}
								value={f.horizon_months}
								onChange={(e) =>
									setF((x) => ({ ...x, horizon_months: Number(e.target.value) }))
								}
							>
								{Array.from({ length: Math.min(24, maxH) }, (_, i) => i + 1).map(
									(m) => (
										<option key={m} value={m}>
											{m} {m === 1 ? 'month' : 'months'}
										</option>
									),
								)}
							</select>
							<span className={styles.hint}>
								Up to {maxH} months can be tested on {history} months of history
							</span>
						</label>
						<label className={`${styles.field} ${styles.fieldWide}`}>
							<span>Business purpose *</span>
							<input
								className={styles.input}
								required
								value={f.purpose}
								maxLength={300}
								placeholder="e.g. Monthly capacity planning for the next six months"
								onChange={(e) => setF((x) => ({ ...x, purpose: e.target.value }))}
							/>
						</label>
						<label className={`${styles.field} ${styles.fieldWide}`}>
							<span>Business definition</span>
							<textarea
								className={styles.input}
								rows={2}
								value={f.business_definition}
								onChange={(e) =>
									setF((x) => ({ ...x, business_definition: e.target.value }))
								}
							/>
						</label>
						<label className={styles.field}>
							<span>Approval tier</span>
							<select
								className={styles.input}
								value={f.approval_tier}
								onChange={(e) =>
									setF((x) => ({
										...x,
										approval_tier: Number(e.target.value) as 1 | 2 | 3,
									}))
								}
							>
								<option value={1}>Tier 1: low impact</option>
								<option value={2}>Tier 2: decision support (one approver)</option>
								<option value={3}>Tier 3: material use (two approvers)</option>
							</select>
						</label>
					</div>
				</section>
				<section className={styles.card} aria-label="Forecast quality policy">
					<header className={styles.head}>
						<div>
							<h3 className={styles.title}>02 — Forecast quality policy</h3>
							<p className={styles.sub}>
								The organisation&apos;s policy (Overview) is the starting point; a
								looser criterion is set in the advanced model lab, with a reason.
							</p>
						</div>
					</header>
					<div className={styles.tiles}>
						{(
							[
								['min_improvement_vs_baseline', 'Baseline improvement', '≥ '],
								['max_abs_bias', 'Maximum absolute bias', '≤ '],
								['holdout_tolerance', 'Holdout tolerance', '≤ +'],
								['max_coverage_gap', '80% coverage gap', '± '],
							] as const
						).map(([k, label, op]) => (
							<div key={k} className={styles.tile}>
								<span className={styles.tileLabel}>{label}</span>
								<strong className={styles.tileValue}>
									{op}
									{pct(policy?.[k])}
								</strong>
							</div>
						))}
					</div>
				</section>
				<section className={styles.card} aria-label="Drivers">
					<header className={styles.head}>
						<div>
							<h3 className={styles.title}>03 — Drivers (optional)</h3>
							<p className={styles.sub}>
								Measures from your other sources that move with this one, month by
								month. Ticked drivers are used by a driver model next to the others;
								Test &amp; drivers then shows how each one moves the forecast.
							</p>
						</div>
					</header>
					{suggestions === null ? (
						<p className={styles.sub}>Looking for measures that move with this one…</p>
					) : suggestions.length === 0 ? (
						<p className={styles.sub}>
							No measure in your sources moves clearly with this one.
						</p>
					) : (
						<ul className={styles.drivers}>
							{suggestions.map((sg) => {
								const key = `${sg.table}.${sg.measure_column}`;
								const on = drivers.some(
									(d) =>
										d.table === sg.table &&
										d.measure_column === sg.measure_column,
								);
								return (
									<li key={key}>
										<label className={on ? styles.driverOn : styles.driver}>
											<input
												type="checkbox"
												checked={on}
												onChange={(e) =>
													setDrivers((ds) =>
														e.target.checked
															? [
																	...ds,
																	{
																		label: sg.label,
																		table: sg.table,
																		date_column: sg.date_column,
																		measure_column:
																			sg.measure_column,
																		aggregation: sg.aggregation,
																		per_day: sg.per_day,
																		semantics: sg.semantics,
																	},
																]
															: ds.filter(
																	(d) =>
																		!(
																			d.table === sg.table &&
																			d.measure_column ===
																				sg.measure_column
																		),
																),
													)
												}
											/>
											<span className={styles.driverName}>{sg.label}</span>
											<span className={styles.hint}>
												correlation {sg.correlation >= 0 ? '+' : '−'}
												{Math.abs(sg.correlation * 100).toFixed(0)}%
											</span>
										</label>
									</li>
								);
							})}
						</ul>
					)}
				</section>
				<div className={styles.actions}>
					<button
						type="button"
						className={styles.ghostBtn}
						onClick={dismiss}
						disabled={busy}
					>
						Dismiss
					</button>
					<button
						type="submit"
						className={styles.inkBtn}
						disabled={!ready || busy}
						title={
							ready
								? undefined
								: 'Fill in the prediction, the purpose and the business owner'
						}
					>
						{busy
							? 'Saving…'
							: canApprove
								? 'Save & test model →'
								: 'Save for approval →'}
					</button>
				</div>
			</div>
			<aside className={styles.side}>
				<section className={styles.profile} aria-label="Forecast profile">
					<p className={styles.eyebrow}>Forecast profile</p>
					<h3 className={styles.profileName}>{c.name}</h3>
					<strong className={styles.big}>{history || '—'}</strong>
					<span className={styles.sub}>months of history, measured on your data</span>
					<dl className={styles.facts}>
						<div>
							<dt>Source</dt>
							<dd>{prettySource(c.target.table, c.target.measure_column)}</dd>
						</div>
						<div>
							<dt>Proposed horizon</dt>
							<dd>{String(c.proposal.horizon_months ?? '—')} months</dd>
						</div>
						<div>
							<dt>Risk</dt>
							<dd>{c.proposal.risk_class ?? '—'}</dd>
						</div>
					</dl>
				</section>
				<section className={styles.card} aria-label="Pre-test on your data">
					<h3 className={styles.ownerTitle}>Pre-test on your data</h3>
					<PretestLine c={c} />
					{pt?.models?.length ? (
						<dl className={styles.facts}>
							{pt.models.map((m) => (
								<div key={m.engine}>
									<dt>{ENGINE_NAMES[m.engine] ?? m.engine}</dt>
									<dd>
										{pct(m.wape, 1)} error ·{' '}
										{m.passes ? 'meets the criteria' : 'below'}
									</dd>
								</div>
							))}
							<div>
								<dt>Baseline</dt>
								<dd>
									{ENGINE_NAMES[pt.baseline ?? ''] ?? pt.baseline}:{' '}
									{pct(pt.baseline_wape, 1)}
								</dd>
							</div>
						</dl>
					) : null}
					{c.proposal.risks ? <p className={styles.sub}>{c.proposal.risks}</p> : null}
				</section>
				<section className={styles.card} aria-label="Business owner">
					<h3 className={styles.ownerTitle}>One owner. Clear accountability.</h3>
					<p className={styles.sub}>
						The business owner signs off the forecast’s suitability and receives its
						alerts; they never tune the algorithms, and cannot be the specification’s
						author.
					</p>
					<span className={owner ? styles.ok : styles.warn}>
						{owner ? `Owner: ${nameOf(owner.email)}` : 'Owner required'}
					</span>
				</section>
			</aside>
		</form>
	);
}
