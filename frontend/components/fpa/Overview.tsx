'use client';

/* Dashboard Overview — the first view under Dashboards (spec v2.0 C3): one tile per dashboard this person may see,
   each a compact preview from the same services and scope as the dashboard (never a second count), opening it by
   click, Enter or Space. A dashboard without data says "Needs data", never a zero. */

import { DotOrText } from '@/components/home/DotNumber';
import Link from 'next/link';
import { useEffect, useState } from 'react';
import { DashboardSwitcher } from '@/components/packs/DashboardSwitcher';
import ps from '@/components/packs/packs.module.css';
import { getJson, type Catalog } from '@/components/packs/tiles';
import w from '@/components/work/work.module.css';
import s from './fpa.module.css';
import { asOf, value, type Money } from './format';
import type { Context, Overview as O, OverviewTile } from './types';
import { Loading, Problem, useFpa } from './ui';

function Spark({ values }: { values: (number | null)[] }) {
	const v = values.filter((x): x is number => x !== null);
	if (v.length < 2) return null;
	const lo = Math.min(...v);
	const hi = Math.max(...v);
	const span = hi - lo || 1;
	const pts = values
		.map((x, i) =>
			x === null ? null : `${(i / (values.length - 1)) * 100},${28 - ((x - lo) / span) * 26}`,
		)
		.filter(Boolean)
		.join(' ');
	return (
		<svg
			viewBox="0 0 100 30"
			width="100%"
			height="30"
			preserveAspectRatio="none"
			aria-hidden="true"
		>
			<polyline
				points={pts}
				fill="none"
				stroke="var(--ff-accent)"
				strokeWidth="1.5"
				vectorEffect="non-scaling-stroke"
			/>
		</svg>
	);
}

function TileCard({ t, money }: { t: OverviewTile; money: Money }) {
	const desc = t.preview_metrics
		.map((m) => `${m.label} ${value(m.value, m.unit, money)}`)
		.join(', ');
	return (
		<Link
			href={t.primary_deep_link}
			className={s.tile}
			aria-label={`${t.title}. ${t.question ?? ''} ${desc}. Open dashboard`}
		>
			<div className={s.tileTop}>
				<div>
					<h2 className={s.tileTitle}>{t.title}</h2>
					{t.question ? <p className={s.tileQ}>{t.question}</p> : null}
				</div>
			</div>
			{t.tabs?.length ? (
				<div className={s.chipTabs} aria-hidden="true">
					{t.tabs.map((x) => (
						<span key={x} className={s.chipTab}>
							{x}
						</span>
					))}
				</div>
			) : null}
			{t.preview_metrics.length ? (
				<div className={s.minis}>
					{t.preview_metrics.map((m) => (
						<div key={m.label} className={s.mini} title={`Derived: ${m.basis}`}>
							<span className={s.miniLabel}>{m.label}</span>
							<span className={s.miniValue}>
								<DotOrText value={value(m.value, m.unit, money)} size={20} />
							</span>
						</div>
					))}
				</div>
			) : (
				<p className={w.muted}>
					{t.data_quality_label ?? 'Needs data: nothing to preview yet.'}
				</p>
			)}
			{t.spark ? <Spark values={t.spark} /> : null}
			<div className={s.tileFoot}>
				<span>{t.preview_asof ? `As of ${asOf(String(t.preview_asof))}` : ''}</span>
				<span className={s.open}>Open dashboard →</span>
			</div>
		</Link>
	);
}

/** The switcher's first stop for an organisation with Budgeting & FP&A: "All dashboards", then each dashboard. */
export const ALL_DASHBOARDS = {
	key: 'all',
	href: '/dashboards',
	title: 'All dashboards',
	kind: 'curated' as const,
};

export function FpaOverview() {
	const ctx = useFpa<Context>('/fpa/context');
	const ov = useFpa<O>('/fpa/overview');
	const [catalog, setCatalog] = useState<Catalog | null>(null);
	useEffect(() => {
		getJson<Catalog>('/api/packs/dashboards')
			.then(setCatalog)
			.catch(() => setCatalog(null));
	}, []);
	const items = [
		ALL_DASHBOARDS,
		...(catalog?.dashboards ?? []).map((d) => ({
			key: `pack:${d.id}`,
			href: `/dashboards/${d.id}`,
			title: d.title,
			kind: 'curated' as const,
		})),
	];
	const money = ctx.data ? { currency: ctx.data.currency, scale: ctx.data.scale } : null;
	return (
		<div className={ps.page}>
			<div className={ps.inner}>
				<DashboardSwitcher items={items} current="all" />
				<div className={ps.top}>
					<div className={ps.titleRow}>
						<h1 className={ps.h1}>All dashboards</h1>
					</div>
				</div>
				{ctx.error ? <Problem error={ctx.error} /> : null}
				{ov.error ? <Problem error={ov.error} /> : null}
				{!ov.data && !ov.error ? <Loading what="Loading the dashboards…" /> : null}
				{ov.data?.empty ? (
					<div className={w.empty} role="status">
						<b>No dashboards yet</b>
						<p className={w.muted}>{ov.data.empty}</p>
					</div>
				) : null}
				{ov.data?.tiles.length && money ? (
					<div className={s.tiles}>
						{ov.data.tiles.map((t) => (
							<TileCard key={t.dashboard_id} t={t} money={money} />
						))}
					</div>
				) : null}
			</div>
		</div>
	);
}
