'use client';

/* Predictive Admin V3, slice 7: AutoGluon's state for the organisation (configured, reachable, version, the models the
   worker may train) and the switch that adds it to the scan's pre-test. Experiments run it whenever the worker answers;
   the pre-test only when switched on, on a bounded number of origins. Everything shown comes from the API. */

import { useCallback, useEffect, useState } from 'react';
import { api } from '@/lib/predict/api';
import { AUTOML_STATE } from './CandidateCards';
import styles from './external.module.css';

type Automl = {
	state: string;
	detail: string;
	version: string | null;
	models: string[];
	time_limit_s: number | null;
	min_periods: number;
	pretest_origins: number;
	pretest_switch: boolean;
	where: string;
};

export function AutomlCard({
	isAdmin,
	askReason,
	say,
}: {
	isAdmin: boolean;
	askReason: (t: string, o?: { hint?: string; confirm?: string }) => Promise<string>;
	say: (t: string, bad?: boolean) => void;
}) {
	const [a, setA] = useState<Automl | null>(null);
	const load = useCallback(() => {
		api<Automl>('/api/predict/automl')
			.then(setA)
			.catch(() => setA(null));
	}, []);
	useEffect(load, [load]);
	if (!a) return null;
	const flip = async () => {
		try {
			const reason = await askReason(
				a.pretest_switch ? 'Take AutoML out of the pre-test' : 'Add AutoML to the pre-test',
				{
					hint: 'For your whole organisation. Each AutoGluon fit is bounded by the worker’s time limit. The reason is stored in the audit trail.',
					confirm: a.pretest_switch ? 'Switch off' : 'Switch on',
				},
			);
			setA(
				await api<Automl>('/api/predict/automl/switch', {
					method: 'PUT',
					body: { enabled: !a.pretest_switch, reason },
				}),
			);
			say(
				a.pretest_switch
					? 'AutoML taken out of the pre-test.'
					: 'AutoML added to the pre-test.',
			);
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') say((e as Error).message, true);
		}
	};
	const shown = a.state;
	return (
		<section className={styles.panel} aria-label="AutoML pre-test">
			<header className={styles.head}>
				<div>
					<p className={styles.eyebrow}>AutoML · AutoGluon TimeSeries</p>
					<h3 className={styles.title}>Test AutoML in the pre-test too?</h3>
					<p className={styles.sub}>
						{a.where} In the pre-test it is fitted at {a.pretest_origins} rolling
						origins and the holdout, on series of at least {a.min_periods} months,
						against the same baselines and criteria.
					</p>
				</div>
				{/* off (worker answers, switch off), ready (on), or switched on while the worker is away */}
				{isAdmin && (a.state === 'off' || a.state === 'ready' || a.pretest_switch) && (
					<button
						type="button"
						className={a.pretest_switch ? styles.ghost : styles.primary}
						onClick={flip}
					>
						{a.pretest_switch ? 'Switch off' : 'Switch on'}
					</button>
				)}
			</header>
			<ul className={styles.providers} aria-label="AutoML state">
				<li className={styles.provider}>
					<b>In the pre-test</b>
					<span
						className={`${styles.state} ${shown === 'ready' ? styles.st_live : shown === 'off' ? '' : styles.st_not_configured}`}
					>
						{shown === 'ready' ? 'On' : (AUTOML_STATE[shown] ?? shown)}
					</span>
					<span className={styles.family}>{a.detail}</span>
				</li>
				<li className={styles.provider}>
					<b>Worker</b>
					<span className={styles.family}>
						{a.version ? `AutoGluon ${a.version}` : 'Version not reported'} · time limit
						per fit {a.time_limit_s ? `${a.time_limit_s} s` : 'set on the worker'}
					</span>
					<span className={styles.family}>
						{a.models.length ? `Models: ${a.models.join(', ')}` : 'Models not reported'}
					</span>
				</li>
			</ul>
		</section>
	);
}
