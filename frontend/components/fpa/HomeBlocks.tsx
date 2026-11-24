'use client';

/* The Budgeting & FP&A blocks of Home (spec v2.0 C4): the two prioritization tiles and the trend against the previous
   close, the distribution of open variances across the group (bar or donut, the same rows as Actuals & Variance), the
   business unit in focus, the insight cards with an Analyse pop-up, and the FP&A Head's approval queue. The rule that
   counts or flags each one sits behind its ⓘ. None of it is model output, so none of it says "AI". */

import Link from 'next/link';
import { useState, type ReactNode } from 'react';
import { Bars, Donut } from '@/components/packs/charts';
import { Info, InsightCardView, ShowAll } from '@/components/work/InsightCards';
import { DotOrText } from '@/components/home/DotNumber';
import { InsightModal } from '@/components/insight/InsightModal';
import h$ from '@/components/home/home.module.css';
import w from '@/components/work/work.module.css';
import s from './fpa.module.css';
import { asOfDay } from '@/components/home/titles';
import { monthYear, value as fmtValue, type Money } from './format';

/** "Oct 2026" for a "2026-10" close; anything else as sent. */
const closeName = (p?: string) => (p && /^\d{4}-\d{2}$/.test(p) ? monthYear(p) : (p ?? ''));
const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export type FpaHome = {
	needs?: string;
	cutoff?: string;
	money?: Money;
	prioritization?: {
		id: string;
		label: string;
		value: number;
		previous: number | null;
		trend: number | null;
		scope: string;
		link: string;
		rule: string;
	}[];
	variances_by_bu?: { bu_id: string; bu_name: string; count: number; amount: number }[];
	insight_cards?: {
		id: string;
		tag: string;
		severity: string;
		headline: string;
		finding: string;
		why: string;
		evidence: { label: string; value: number | string | null; unit: string }[];
		actions: string[];
		link: string;
	}[];
	focus?: {
		bu_id: string;
		bu_name: string;
		bullets: string[];
		why: string;
		recommendation: string;
		decider: string;
		ask: string;
	} | null;
	head_queue?: Record<string, number> | null;
};

/** One FP&A prioritization tile (an AI Cockpit widget): `variances` (material variances open) or `submissions`
    (submissions outstanding), as the FP&A cockpit returns it. Nothing when the row is not there. */
export function FpaKpiTile({ f, id }: { f: FpaHome; id: 'variances' | 'submissions' }) {
	const p = (f.prioritization ?? []).find((x) => x.id === id);
	if (!p) return null;
	return (
		<div className={h$.card}>
			<span className={w.kpiEyebrow}>
				{p.label}
				<Info text={p.rule} />
			</span>
			<Link href={p.link} className={w.kpiLink} aria-label={`${p.label}: ${p.value}`}>
				<DotOrText value={p.value} size={40} className={h$.dots} />
			</Link>
			<span className={w.small}>
				{p.scope}
				{p.trend === null
					? ''
					: p.trend === 0
						? ' · same as the previous close'
						: ` · ${p.trend > 0 ? '+' : '−'}${Math.abs(p.trend)} vs the previous close`}
			</span>
		</div>
	);
}

/** Two or more KPI tiles side by side (the AI Cockpit puts adjacent FP&A KPI widgets in one pair). */
export function FpaKpiPair({ children }: { children: ReactNode }) {
	return <div className={w.kpiPair}>{children}</div>;
}

/** Open material variance cases per business unit, as bars or a pie (an AI Cockpit widget). */
export function FpaOpenVariances({ f }: { f: FpaHome }) {
	const [view, setView] = useState<'bar' | 'pie'>('bar');
	const dist = f.variances_by_bu ?? [];
	const total = dist.reduce((a, x) => a + x.count, 0);
	return (
		<div className={h$.card}>
			<div className={w.spread}>
				<span className={w.kpiEyebrow}>
					Open variances across the group
					<Info
						text={`Open material variance cases per business unit at the ${closeName(f.cutoff)} close, ${total} in all; the same cases as Actuals & Variance.`}
					/>
				</span>
				<span className={s.pillRow} role="radiogroup" aria-label="Chart">
					{(['bar', 'pie'] as const).map((x) => (
						<button
							key={x}
							type="button"
							role="radio"
							aria-checked={view === x}
							className={`${s.pill} ${view === x ? s.pillOn : ''}`}
							onClick={() => setView(x)}
						>
							{x === 'bar' ? 'Bar' : 'Pie'}
						</button>
					))}
				</span>
			</div>
			{dist.length ? (
				view === 'bar' ? (
					<Bars
						rows={dist.map((d) => ({ label: d.bu_name, value: d.count }))}
						f="number"
					/>
				) : (
					<Donut
						rows={dist.map((d) => ({ label: d.bu_name, value: d.count }))}
						f="number"
						centerLabel={`${total} open`}
					/>
				)
			) : (
				<p className={w.small}>
					No material variance open at the {closeName(f.cutoff)} close.
				</p>
			)}
		</div>
	);
}

/** The FP&A blocks of the Prioritization column in their default order (the two KPI tiles, the open variances). */
export function FpaPrioritization({ f }: { f: FpaHome }) {
	if (f.needs) return <p className={w.small}>{f.needs}</p>;
	return (
		<>
			<FpaKpiPair>
				<FpaKpiTile f={f} id="variances" />
				<FpaKpiTile f={f} id="submissions" />
			</FpaKpiPair>
			<FpaOpenVariances f={f} />
		</>
	);
}

export function FpaFocus({ f }: { f: FpaHome }) {
	const [all, setAll] = useState(false);
	if (!f.focus) return null;
	const x = f.focus;
	return (
		<div className={h$.card}>
			<span className={w.kpiEyebrow}>
				Business unit in focus
				<Info label="Why this unit is in focus" text={x.why} />
			</span>
			<b className={w.focusTitle}>{x.bu_name}</b>
			<ul className={h$.wellList}>
				{(all ? x.bullets : x.bullets.slice(0, 2)).map((b) => (
					<li key={b}>{b}</li>
				))}
			</ul>
			<ShowAll shown={2} total={x.bullets.length} open={all} onToggle={() => setAll(!all)} />
			<p className={w.homeBody}>
				{x.recommendation} <span className={w.small}>{x.decider} decide.</span>
			</p>
			<a className={w.link} href={`/chat?ask=${encodeURIComponent(x.ask)}`}>
				Ask the agent
			</a>
		</div>
	);
}

/** The FP&A insight cards in Home's card look; ↗ opens the card's own pop-up (the rows behind it, the rule, the
    actions). At most `limit` cards. */
export function FpaCards({ f, limit }: { f: FpaHome; limit?: number }) {
	const [open, setOpen] = useState<string | null>(null);
	const [ev, setEv] = useState(false);
	const money = f.money ?? { currency: '', scale: null };
	const all = f.insight_cards ?? [];
	const card = all.find((c) => c.id === open) ?? null;
	return (
		<>
			{all.slice(0, limit ?? all.length).map((c) => (
				<InsightCardView
					key={c.id}
					title={c.headline}
					tag={c.tag}
					headline={c.finding}
					info={c.why}
					infoLabel="Why this is flagged"
					evidence={c.evidence.slice(0, 3).map((e) => ({
						key: e.label,
						label: `${e.label}: ${fmtValue(e.value, e.unit, money)}`,
					}))}
					asOf={asOfDay(f.cutoff)}
					expand={{ label: `Analyse ${c.headline}`, onClick: () => setOpen(c.id) }}
				/>
			))}
			{card ? (
				<InsightModal
					eyebrow={card.tag}
					title={card.headline}
					headline={card.finding}
					figures={card.evidence.slice(0, 4).map((e) => ({
						label: e.label,
						value: fmtValue(e.value, e.unit, money),
					}))}
					insights={[{ title: card.why, text: '' }]}
					actions={card.actions.map((a) => ({ text: a }))}
					buttons={[
						{ label: 'Open dashboard', href: card.link },
						{
							label: 'Ask the agent',
							href: `/chat?ask=${encodeURIComponent(`${card.headline}: what drives it and what should we do?`)}`,
							external: true,
						},
						{
							label: ev ? 'Hide evidence' : 'View evidence',
							onClick: () => setEv(!ev),
						},
					]}
					below={
						ev ? (
							<ul className={h$.wellList} style={{ marginTop: 18 }}>
								{card.evidence.map((e) => (
									<li key={e.label}>
										{e.label}: {fmtValue(e.value, e.unit, money)} — from the
										organisation&apos;s actuals, plans and scenario runs at the{' '}
										{closeName(f.cutoff)} close
									</li>
								))}
							</ul>
						) : null
					}
					onClose={() => {
						setOpen(null);
						setEv(false);
					}}
				/>
			) : null}
		</>
	);
}

export function HeadQueueTile({ f }: { f: FpaHome }) {
	const q = f.head_queue;
	if (!q) return null;
	const n = (k: string) => q[k] ?? 0;
	const findings = n('postgate_findings');
	const kinds = [
		n('override_advisory') ? `${n('override_advisory')} advisory` : '',
		n('needs_rework') ? `${n('needs_rework')} blocking` : '',
	].filter(Boolean);
	const reviews = [
		n('running') ? plural(n('running'), 'final review running', 'final reviews running') : '',
		n('unavailable') ? `${n('unavailable')} unavailable` : '',
	].filter(Boolean);
	const lines = [
		n('pending_gates')
			? plural(n('pending_gates'), 'gate decision pending', 'gate decisions pending')
			: '',
		findings
			? `${plural(findings, 'post-gate finding', 'post-gate findings')}${kinds.length ? `: ${kinds.join(', ')}` : ''}`
			: '',
		reviews.join(' · '),
	].filter(Boolean);
	return (
		<div className={h$.card}>
			<div className={w.spread}>
				<span className={w.kpiEyebrow}>
					FP&amp;A Head approval queue
					<Info text="FP&A gates waiting for the FP&A Head, and their final agent reviews, in this organisation." />
				</span>
				<Link className={w.link} href="/work?scope=all&module=budgeting_fpa">
					Open
				</Link>
			</div>
			{lines.length ? (
				<ul className={h$.wellList}>
					{lines.map((l) => (
						<li key={l}>{l}</li>
					))}
				</ul>
			) : (
				<p className={w.small}>Nothing waiting for the FP&amp;A Head.</p>
			)}
		</div>
	);
}
