'use client';

/* 04 Approvals in the studio, as in the reference: one decision queue for the selected prediction — how many decisions
   are done, who decides each one, which is due now — built from the version's governance state (the API decides who
   may decide; governance.state). Decisions are recorded in the existing approval center, opened from the item due. */

import { useEffect, useState } from 'react';
import { api } from '@/lib/predict/api';
import styles from './queue.module.css';

type Item = { item: string; ok: boolean; detail?: string | null };
type Passport = {
	status: string;
	sections: {
		governance: {
			mode?: 'admin' | 'separated';
			tier?: number;
			items: Item[];
			blocked_by: string[];
		};
	};
};

// who decides an item: the role (or the owner by name); the automatic checks are measured, an override is the admin's
const decider = (item: string, owner: string | null, mode?: string): string => {
	if (item.startsWith('Prediction specification')) return 'Administrator';
	if (item.startsWith('Model documentation') || item.startsWith('Data quality'))
		return 'Automatic check';
	if (item.startsWith('Rolling backtests'))
		return 'Automatic check · an administrator may override a criterion';
	if (item.startsWith('Independent validation')) return 'Model validator (not the developer)';
	if (item.startsWith('Business owner'))
		return owner ? `${owner} · business owner` : 'Business owner';
	if (item.startsWith('Administrator approval')) return 'Administrator (not the developer)';
	if (item.startsWith('Approval'))
		return mode === 'admin'
			? 'Administrator'
			: 'Approver(s), different people from the developer';
	return '—';
};

export function ApprovalQueue({
	modelId,
	label,
	owner,
	onOpen,
}: {
	modelId: number;
	/** the version, e.g. "AutoARIMA v1.1" */
	label: string;
	owner: string | null;
	/** open the approval center of this version, where the decisions are recorded */
	onOpen: () => void;
}) {
	const [p, setP] = useState<Passport | null>(null);
	useEffect(() => {
		let live = true;
		api<Passport>(`/api/predict/models/${modelId}`)
			.then((d) => live && setP(d))
			.catch(() => live && setP(null));
		return () => {
			live = false;
		};
	}, [modelId]);
	if (!p) return null;
	const g = p.sections.governance;
	const deployed = p.status === 'deployed';
	const steps: (Item & { who: string })[] = [
		...g.items.map((i) => ({ ...i, who: decider(i.item, owner, g.mode) })),
		{
			item: 'Authorise the deployment',
			ok: deployed,
			detail: deployed ? 'in production' : null,
			who: 'Administrator',
		},
	];
	const done = steps.filter((s) => s.ok).length;
	const due = steps.findIndex((s) => !s.ok);
	return (
		<section className={styles.wrap} aria-label="Approval queue">
			<div className={styles.top}>
				<div className={styles.progress}>
					<p className={styles.eyebrow}>Approval progress</p>
					<strong className={styles.big}>
						{done}
						<span>/{steps.length}</span>
					</strong>
					<span className={styles.sub}>decisions and checks completed</span>
					<span className={styles.bar} aria-hidden="true">
						<span style={{ width: `${(done / steps.length) * 100}%` }} />
					</span>
				</div>
				<div className={styles.summary}>
					<h3 className={styles.title}>{label}</h3>
					<div className={styles.chips}>
						{g.tier ? <span className={styles.chip}>Tier {g.tier}</span> : null}
						<span className={styles.chip}>
							{g.mode === 'admin' ? 'Administrator approval' : 'Separate roles'}
						</span>
						<span className={styles.chip}>
							{p.status.charAt(0).toUpperCase() +
								p.status.slice(1).replace(/_/g, ' ')}
						</span>
					</div>
					<dl className={styles.kv}>
						<dt>Business owner</dt>
						<dd>{owner ?? 'Not named'}</dd>
						<dt>Next action</dt>
						<dd>
							{due === -1 ? 'None: authorised and in production' : steps[due].item}
						</dd>
					</dl>
				</div>
			</div>
			<header>
				<p className={styles.eyebrow}>Action queue</p>
				<h3 className={styles.queueTitle}>Who needs to decide?</h3>
			</header>
			<ol className={styles.list}>
				{steps.map((s, i) => {
					const state = s.ok ? 'done' : i === due ? 'awaiting' : 'queued';
					return (
						<li key={s.item} className={styles[`row_${state}`]}>
							<span className={styles.num}>{String(i + 1).padStart(2, '0')}</span>
							<span className={styles.body}>
								<strong>{s.item}</strong>
								{s.detail ? (
									<span className={styles.detail}>{s.detail}</span>
								) : null}
								<span className={styles.who}>{s.who}</span>
							</span>
							<span className={styles[`st_${state}`]}>
								{state === 'done'
									? 'Done'
									: state === 'awaiting'
										? 'Awaiting decision'
										: 'Queued'}
							</span>
							{state === 'awaiting' && !s.who.startsWith('Automatic') && (
								<button type="button" className={styles.open} onClick={onOpen}>
									Open approval center →
								</button>
							)}
						</li>
					);
				})}
			</ol>
		</section>
	);
}
