'use client';

/* Admin → Overview: how the organisation uses Frontier Finance. Every number is a count of rows (people, sign-ins in
   the last 7 days, questions, ratings, what is set up); nothing is estimated. */

import { PageHeader } from '@components/work/ui';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import styles from './admin.module.css';
import { plainError } from '@lib/failText';
import { adminBrowserService } from '@core/services/browser/admin';

type Overview = {
	organisation: string;
	people: number;
	admins: number;
	without_function: number;
	active_7d: number;
	questions_total: number;
	questions_14d: { day: string; n: number }[];
	ratings: { up: number; down: number; comments: number };
	tasks: number;
	schedules: number;
	dashboards: number;
	own_dashboards: number;
	shared_dashboards: number;
	tile_analyses: number;
	reports: number;
	models: Record<string, number>;
	modules: number;
	modules_total?: number;
	/** AI health over 30 days from ai_agent_run (as in AI governance → Run log) */
	ai?: {
		runs_30d?: number;
		failed_30d?: number;
		cost_30d_usd?: number | null;
		cost_basis?: string;
		unregistered_30d?: number;
	};
};

const day = (iso: string) =>
	new Date(`${iso}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric' });

export function AdminOverview() {
	const [o, setO] = useState<Overview | null>(null);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => {
		adminBrowserService
			.getOverview()
			.then(async (r) =>
				r.ok
					? r.json()
					: Promise.reject(
							new Error((await r.json().catch(() => ({}))).detail ?? 'Not available'),
						),
			)
			.then(setO)
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	if (error)
		return (
			<div className={styles.page}>
				<p className={styles.error}>{error}</p>
			</div>
		);
	if (!o)
		return (
			<div className={styles.page}>
				<div className={styles.skeleton} />
			</div>
		);
	const max = Math.max(1, ...o.questions_14d.map((d) => d.n));
	const last14 = o.questions_14d.reduce((a, d) => a + d.n, 0);
	const rated = o.ratings.up + o.ratings.down;
	const inProduction = o.models.deployed ?? 0;
	return (
		<div className={styles.page}>
			<PageHeader
				title="Overview"
				sub={`How ${o.organisation} uses Frontier Finance: counts of what is recorded, nothing estimated.`}
			/>

			<section className={styles.stats} aria-label="Headline figures">
				<div className={styles.stat}>
					<span>People</span>
					<b>{o.people}</b>
					<small>
						{o.admins} admin{o.admins === 1 ? '' : 's'} · {o.without_function} without a
						function
					</small>
				</div>
				<div className={styles.stat}>
					<span>Signed in, last 7 days</span>
					<b>{o.active_7d}</b>
					<small>of {o.people} people</small>
				</div>
				<div className={styles.stat}>
					<span>Questions asked</span>
					<b>{o.questions_total}</b>
					<small>{last14} in the last 14 days</small>
				</div>
				<div className={styles.stat}>
					<span>Answers rated</span>
					<b>{rated}</b>
					<small>
						<span className={styles.up}>{o.ratings.up} up</span> ·{' '}
						<span className={styles.down}>{o.ratings.down} down</span> ·{' '}
						{o.ratings.comments} with a comment
					</small>
				</div>
			</section>

			<div className={styles.two}>
				<section className={styles.panel} aria-label="Questions per day">
					<h2>Questions per day</h2>
					<p className={styles.muted}>
						The last 14 days; each bar is the number of questions asked that day.
					</p>
					<div
						className={styles.bars}
						role="img"
						aria-label={`Questions per day, last 14 days: ${last14} in total`}
					>
						{o.questions_14d.map((d) => (
							<div
								key={d.day}
								className={styles.bar}
								style={{ height: `${(d.n / max) * 100}%` }}
								title={`${new Date(`${d.day}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}: ${d.n}`}
							>
								{d.n > 0 && <span className={styles.barValue}>{d.n}</span>}
							</div>
						))}
					</div>
					<div className={styles.barAxis} aria-hidden>
						{o.questions_14d.map((d) => (
							<span key={d.day}>{day(d.day)}</span>
						))}
					</div>
				</section>
				<section className={styles.panel} aria-label="What is set up">
					<h2>What is set up</h2>
					<ul className={styles.list}>
						<li>
							<b>Modules switched on</b>
							<span className={styles.num}>
								{o.modules}
								{o.modules_total ? ` of ${o.modules_total}` : ''}
							</span>
						</li>
						<li>
							<b>Curated dashboards</b>
							<span className={styles.num}>{o.dashboards}</span>
						</li>
						<li>
							<b>Dashboards people made</b>
							<span className={styles.num}>
								{o.own_dashboards} · {o.shared_dashboards} shared
							</span>
						</li>
						<li>
							<b>Saved tile analyses</b>
							<span className={styles.num}>{o.tile_analyses}</span>
						</li>
						<li>
							<b>Report decks</b>
							<span className={styles.num}>{o.reports}</span>
						</li>
						<li>
							<b>Report schedules</b>
							<span className={styles.num}>{o.schedules}</span>
						</li>
						<li>
							<b>Scheduled agent tasks</b>
							<span className={styles.num}>{o.tasks}</span>
						</li>
						<li>
							<b>Agent runs (30 days)</b>
							<span className={styles.num}>
								{o.ai?.runs_30d ?? 0}
								{o.ai?.failed_30d ? ` · ${o.ai.failed_30d} failed` : ''}
							</span>
						</li>
						<li title={o.ai?.cost_basis}>
							<b>AI cost (30 days)</b>
							<span className={styles.num}>
								{o.ai?.cost_30d_usd == null
									? 'not recorded'
									: `$${o.ai.cost_30d_usd.toFixed(2)} ⓘ`}
							</span>
						</li>
						<li>
							<b>Prediction models in production</b>
							<span className={styles.num}>{inProduction}</span>
						</li>
					</ul>
				</section>
			</div>

			<section className={styles.panel} aria-label="Next steps">
				<h2>Next steps</h2>
				<ul className={styles.list}>
					{o.without_function > 0 && (
						<li>
							<span>
								{o.without_function}{' '}
								{o.without_function === 1 ? 'person has' : 'people have'} no
								business function and see every dashboard.
							</span>
							<Link className={styles.link} href="/admin/people">
								Assign functions
							</Link>
						</li>
					)}
					{(o.ai?.failed_30d ?? 0) > 0 && (
						<li>
							<span>
								{o.ai!.failed_30d} agent run{o.ai!.failed_30d === 1 ? '' : 's'}{' '}
								failed in the last 30 days.
							</span>
							<Link className={styles.link} href="/admin/ai-governance">
								Open the run log
							</Link>
						</li>
					)}
					{(o.ai?.unregistered_30d ?? 0) > 0 && (
						<li>
							<span>
								{o.ai!.unregistered_30d} model call
								{o.ai!.unregistered_30d === 1 ? ' was' : 's were'} made by no
								registered agent.
							</span>
							<Link className={styles.link} href="/admin/agents">
								See the agents
							</Link>
						</li>
					)}
					{o.ratings.down > 0 && (
						<li>
							<span>
								{o.ratings.down} answer{o.ratings.down === 1 ? ' was' : 's were'}{' '}
								rated down.
							</span>
							<Link className={styles.link} href="/admin/feedback">
								Read the feedback
							</Link>
						</li>
					)}
					<li>
						<span>Decide which business functions see each dashboard.</span>
						<Link className={styles.link} href="/admin/dashboards">
							Dashboards and access
						</Link>
					</li>
				</ul>
			</section>
		</div>
	);
}
