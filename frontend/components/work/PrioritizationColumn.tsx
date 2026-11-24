'use client';

/* The AI Cockpit's Prioritization column as a list of widgets (owner, 12 Nov 2026). Which widgets, and in which
   order, is the organisation's list from the Home overview (`prioritization_widgets`; an organisation administrator
   sets it in Admin → AI Cockpit, the catalogue is `work/widgets.py`). Every widget renders figures the overview
   already holds; an unknown id renders nothing. An approved forecast is a widget too (`forecast:<prediction>`). Adjacent FP&A KPI widgets sit side by side as one pair. The projects moved to the fourth column (Workspaces.tsx; owner,
   18 Nov 2026). */

import Link from 'next/link';
import type { ReactNode } from 'react';
import {
	FpaKpiPair,
	FpaKpiTile,
	FpaOpenVariances,
	HeadQueueTile,
} from '@/components/fpa/HomeBlocks';
import h$ from '@/components/home/home.module.css';
import { DotNumber } from '@/components/home/DotNumber';
import { itemLine } from '@/components/home/titles';
import { DashboardTileWidget } from './DashboardTileWidget';
import { ForecastCockpitCard } from './ForecastCockpitCard';
import { StageBar } from './Stages';
import type { HomeOverview } from './types';
import { day, MODULE_LABEL } from './ui';
import w from './work.module.css';

/** The column's default when the API does not send a list (the order the column had before it was a list). */
export const DEFAULT_PRIORITIZATION = [
	'decisions_waiting',
	'fpa_material_variances',
	'fpa_submissions_outstanding',
	'fpa_open_variances',
	// 'open_work_by_module' is off by default (owner, 20 Nov 2026); still in Admin's widget library
];

const KPI: Record<string, 'variances' | 'submissions'> = {
	fpa_material_variances: 'variances',
	fpa_submissions_outstanding: 'submissions',
};

const label = (m: string) =>
	MODULE_LABEL[m] ?? (m === 'legacy' ? 'Legacy tasks' : m === 'other' ? 'Other' : m);

function DecisionsHero({ h }: { h: HomeOverview }) {
	// with no decision waiting, the hero shows the most urgent other item, or a calm "You're clear"
	const urgent = h.counts.decisions === 0 ? (h.priorities[0] ?? null) : null;
	if (h.counts.decisions > 0)
		return (
			<Link href="/home?cockpit=1" className={`${h$.hero} ${h$.heroGreen}`} scroll={false}>
				<span className={h$.heroLabel}>Decisions waiting</span>
				<DotNumber value={h.counts.decisions} size={54} className={h$.heroDots} />
				<span className={h$.heroSub}>
					{h.counts.decisions === 1
						? 'needs your decision or review'
						: 'need your decision or review'}
				</span>
			</Link>
		);
	if (urgent)
		return (
			<Link
				href={
					urgent.legacy
						? urgent.legacy.open
						: `/home?cockpit=${encodeURIComponent(urgent.id)}`
				}
				className={`${h$.hero} ${h$.heroGreen}`}
				scroll={false}
			>
				<span className={h$.heroLabel}>Most urgent · no decisions waiting</span>
				<span className={h$.heroText} data-no-translate>
					{itemLine(urgent.title)}
				</span>
				<span className={h$.heroSub}>
					{urgent.due_at ? `Due ${day(urgent.due_at)}` : urgent.state_label}
				</span>
			</Link>
		);
	return (
		<div className={`${h$.hero} ${h$.heroCalm}`} role="status">
			<span className={h$.heroCheck} aria-hidden="true">
				<svg viewBox="0 0 16 16" width="22" height="22">
					<path
						d="M3.5 8.5l3 3 6-7"
						fill="none"
						stroke="currentColor"
						strokeWidth="1.6"
						strokeLinecap="round"
						strokeLinejoin="round"
					/>
				</svg>
			</span>
			<span className={h$.heroText}>You&apos;re clear</span>
			<span className={h$.heroSub}>No decisions or open work waiting for you.</span>
		</div>
	);
}

function Projects({ h }: { h: HomeOverview }) {
	const own = new Set((h.projects ?? []).map((p) => p.id));
	const runs = [
		...(h.projects ?? []).map((p) => ({
			id: p.id,
			title: p.name,
			href: `/projects/${p.id}`,
			stages: p.stages,
		})),
		...(h.processes ?? [])
			.filter((p) => !p.project_id || !own.has(p.project_id))
			.map((p) => ({
				id: p.id,
				title: p.title,
				href: `/processes/${p.id}`,
				stages: p.stages,
			})),
	];
	return (
		<div className={h$.card}>
			<div className={h$.cardHead}>
				<span className={h$.cardTitle}>Your workspaces</span>
				<Link href="/projects" className={h$.roundBtn} aria-label="All workspaces">
					↗
				</Link>
			</div>
			{runs.slice(0, 2).map((p) => (
				<Link key={p.id} href={p.href} className={h$.well}>
					<b data-no-translate>{p.title}</b>
					<StageBar stages={p.stages} />
				</Link>
			))}
			{!runs.length ? <p className={h$.muted}>No workspaces or processes yet.</p> : null}
		</div>
	);
}

function OpenWorkByModule({ h }: { h: HomeOverview }) {
	const modules = Object.entries(h.by_module ?? {}).sort((a, b) => b[1] - a[1]);
	if (!modules.length) return null;
	return (
		<div className={h$.card}>
			<span className={h$.cardTitle}>Open work by module</span>
			{modules.map(([m, v]) => (
				<Link
					key={m}
					href={m === 'legacy' || m === 'other' ? '/work' : `/work?module=${m}`}
					className={h$.listPill}
					title={`${v} of your open items`}
				>
					<span>{label(m)}</span>
					<span className={h$.count}>{v}</span>
				</Link>
			))}
		</div>
	);
}

/** The column's widgets, in the organisation's order. */
export function PrioritizationWidgets({ h }: { h: HomeOverview }) {
	const ids = h.prioritization_widgets ?? DEFAULT_PRIORITIZATION;
	const f = h.fpa;
	const out: ReactNode[] = [];
	let pair: ReactNode[] = [];
	let fpaNoteShown = false;
	const flush = () => {
		if (pair.length === 1) out.push(pair[0]);
		else if (pair.length > 1)
			out.push(<FpaKpiPair key={`pair-${out.length}`}>{pair}</FpaKpiPair>);
		pair = [];
	};
	for (const id of ids) {
		const fpaWidget = id.startsWith('fpa_');
		if (fpaWidget && f?.needs) {
			// the FP&A figures could not be read: say so once, where the first FP&A widget would be
			flush();
			if (!fpaNoteShown)
				out.push(
					<p key={id} className={w.small}>
						{f.needs}
					</p>,
				);
			fpaNoteShown = true;
			continue;
		}
		const kpi = KPI[id];
		if (kpi) {
			if (f) pair.push(<FpaKpiTile key={id} f={f} id={kpi} />);
			continue;
		}
		flush();
		if (id === 'decisions_waiting') out.push(<DecisionsHero key={id} h={h} />);
		else if (id === 'projects') out.push(<Projects key={id} h={h} />);
		else if (id === 'open_work_by_module') out.push(<OpenWorkByModule key={id} h={h} />);
		else if (id === 'fpa_open_variances' && f) out.push(<FpaOpenVariances key={id} f={f} />);
		else if (id === 'fpa_head_queue' && f) out.push(<HeadQueueTile key={id} f={f} />);
		else if (id.startsWith('tile:')) out.push(<DashboardTileWidget key={id} id={id} />);
		else if (id.startsWith('forecast:')) {
			// an approved forecast (its figures come with the overview; none when it lost its approval)
			const c = h.prioritization_forecasts?.[id];
			if (c) out.push(<ForecastCockpitCard key={id} c={c} />);
		}
	}
	flush();
	if (!ids.length)
		return (
			<p className={h$.muted}>
				No widgets in this column. An administrator chooses them in Admin → AI Cockpit.
			</p>
		);
	return <>{out}</>;
}
