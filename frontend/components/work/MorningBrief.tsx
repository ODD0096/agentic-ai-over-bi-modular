'use client';

/* The AI Cockpit's Morning brief (owner, 12 Nov 2026): written by the Morning brief agent for the signed-in person,
   read from the stored brief only (Home never asks a model). Refresh queues a new brief and the card follows it until
   it is written. Every block carries the rows it cites (in its pop-up); sentences the grounding check could not
   find in the evidence were dropped by the API and are never shown. The prompt is edited in Personalization.

   The brief reads as an executive's plan for the day (owner, 18 Nov 2026): today's focus, then short blocks with a
   headline and one line. A block opens the centred pop-up with what the figures show ("AI Insights"), the suggested
   next steps (proposals) and the evidence; ✕ takes it off the person's Home (the brief itself is kept, Undo puts it
   back).

   Each section shows its first two blocks and the card does not scroll inside itself (owner, 20 Nov 2026). The rest
   open with a liquid reveal while the pointer rests on the section, or on a press of the centred "+n" (owner,
   22 Nov 2026: "+1 in the middle instead of show more, expanding with a liquid transition when I hover"). */

import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';
import { InsightModal } from '@/components/insight/InsightModal';
import h$ from '@/components/home/home.module.css';
import {
	briefApi,
	type BriefBullet,
	type BriefEvidence,
	type MorningBriefView,
} from './morningBriefApi';
import s from './morningBrief.module.css';
import { plainError } from '@/lib/failText';

const KIND: Record<BriefBullet['kind'], string> = {
	top: 'Top priority',
	insight: 'Insight',
	attention: 'Needs attention',
	coming: 'Coming up',
	changed: 'Changed',
	decide: 'Decide',
	risk: 'Risk',
	other: 'Note',
};

// the brief's four sections (owner, 20 Nov 2026); a stored brief's earlier kinds fall into the nearest section
const SECTIONS: { id: 'top' | 'insight' | 'attention' | 'coming'; title: string; sub: string }[] = [
	{
		id: 'top',
		title: 'Your top priority',
		sub: 'The most important item based on your role and responsibilities.',
	},
	{
		id: 'insight',
		title: 'What happened in the last 24 hours',
		sub: 'What changed, was flagged or highlighted.',
	},
	{
		id: 'attention',
		title: 'Needs your attention',
		sub: 'Follow-ups, decisions and outstanding work.',
	},
	{ id: 'coming', title: 'Coming up', sub: 'Upcoming milestones and relevant events.' },
];
const SECTION_OF: Record<BriefBullet['kind'], (typeof SECTIONS)[number]['id']> = {
	top: 'top',
	insight: 'insight',
	attention: 'attention',
	coming: 'coming',
	changed: 'insight',
	risk: 'insight',
	decide: 'attention',
	other: 'attention',
};
const PER_SECTION = 2; // two blocks per section on its face, the rest on hover or "+n" (owner, 20 and 22 Nov 2026)
const POLL_MS = 4000;
const POLL_MAX = 45; // about three minutes, then the person can refresh again

const time = (iso: string | null | undefined) =>
	iso ? new Date(iso).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' }) : '';
const day = (v: string | null | undefined) => {
	if (!v) return '';
	const d = new Date(v);
	return Number.isNaN(d.getTime())
		? v
		: d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
};
/** The column's title. Resting the pointer on it (or focusing it) shows one pill, "Edit Morning Brief", in the look
 *  of the column buttons (owner, 22 Nov 2026: the line under the brief removed; on hover "just Edit Morning Brief"). */
export function MorningBriefTitle({ id }: { id?: string }) {
	return (
		<span className={s.headTip}>
			<h2 id={id} className={h$.colTitle} tabIndex={0}>
				Morning brief
			</h2>
			<span className={s.headPop}>
				<Link href="/personalize#brief" className={h$.glassBtn}>
					Edit Morning Brief
				</Link>
			</span>
		</span>
	);
}

/** The column head's refresh button (owner, 12 Nov 2026: a refresh button in place of the "by …" line); who wrote
    the brief and when stays in its tooltip. */
export function MorningBriefColumnHead({
	v,
	onRefresh,
}: {
	v: MorningBriefView | null;
	onRefresh: () => void;
}) {
	const b = v?.brief;
	const busy = !!v?.pending;
	const by = `Written by the Morning brief agent${b?.generated_at ? ` at ${time(b.generated_at)}` : ''}`;
	return (
		<button
			type="button"
			className={`${h$.roundBtn} ${busy ? s.spin : ''}`}
			aria-label={busy ? 'The brief is being written' : `Refresh the Morning brief. ${by}`}
			title={busy ? 'Being written…' : `Refresh · ${by}`}
			disabled={busy}
			onClick={onRefresh}
		>
			↻
		</button>
	);
}

export function useMorningBrief() {
	const [v, setV] = useState<MorningBriefView | null>(null);
	const [error, setError] = useState<string | null>(null);
	const polls = useRef(0);
	const load = useCallback(() => {
		briefApi
			.get()
			.then((x) => {
				setV(x);
				setError(null);
			})
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	useEffect(() => {
		load();
	}, [load]);
	useEffect(() => {
		if (!v?.pending || polls.current >= POLL_MAX) return;
		const t = setTimeout(() => {
			polls.current += 1;
			load();
		}, POLL_MS);
		return () => clearTimeout(t);
	}, [v, load]);
	const refresh = useCallback(() => {
		polls.current = 0;
		setError(null);
		briefApi
			.refresh()
			.then(setV)
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	const hide = useCallback((briefId: string, index: number, hidden: boolean) => {
		setError(null);
		briefApi
			.hideBlock(briefId, index, hidden)
			.then(setV)
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	return { v, error, refresh, hide };
}

const KIND_TONE: Record<BriefBullet['kind'], 'high' | 'medium' | 'low' | 'ok'> = {
	top: 'high',
	insight: 'low',
	attention: 'medium',
	coming: 'low',
	risk: 'high',
	decide: 'medium',
	changed: 'low',
	other: 'low',
};

/** One block of the plan: the bold headline and its line as one sentence; opens the pop-up, ✕ takes it off Home.
    The top priority also shows its status, owner and recommended next step (owner, 20 Nov 2026). */
function Block({
	x,
	top,
	item,
	onOpen,
	onHide,
}: {
	x: BriefBullet;
	top?: boolean;
	item: BriefEvidence | null;
	onOpen: () => void;
	onHide: () => void;
}) {
	const text = (
		<span className={s.blockText} data-no-translate>
			{x.title ? <b className={s.blockTitle}>{x.title.replace(/[.\s]+$/, '')}.</b> : null}{' '}
			{x.text}
		</span>
	);
	return (
		<li className={`${s.block} ${top ? s.blockTop : s.blockDot}`}>
			{/* a block about one of the person's open items opens that item itself (one object, decided in one place;
			    owner, 22 Nov 2026: "clicking the observation opens the item, no 'Open the item' written"); any other
			    block opens its pop-up */}
			{item?.link ? (
				<Link href={item.link} scroll={false} className={s.blockOpen}>
					{text}
				</Link>
			) : (
				<button type="button" className={s.blockOpen} onClick={onOpen}>
					{text}
				</button>
			)}
			{top && (x.status || x.owner) ? (
				<span className={s.topMeta}>
					{x.status ? (
						<span className={s.status} data-no-translate>
							{x.status}
						</span>
					) : null}
					{x.owner ? (
						<span className={s.owner} data-no-translate>
							Owner: {x.owner}
						</span>
					) : null}
				</span>
			) : null}
			{top && x.next?.[0] ? (
				<p className={s.nextStep} data-no-translate>
					<b>Recommended next step:</b> {x.next[0]}
				</p>
			) : null}
			<button
				type="button"
				className={s.blockHide}
				aria-label={`Remove “${x.title || x.text}” from your Home`}
				title="Remove from your Home"
				onClick={onHide}
			>
				×
			</button>
		</li>
	);
}

export function MorningBriefCard({
	v,
	error,
	onRefresh,
	onHide,
}: {
	v: MorningBriefView | null;
	error: string | null;
	onRefresh: () => void;
	onHide?: (briefId: string, index: number, hidden: boolean) => void;
}) {
	const b = v?.brief ?? null;
	const rows = new Map((b?.evidence ?? []).map((e) => [e.id, e]));
	const busy = !!v?.pending;
	const [open, setOpen] = useState<number | null>(null);
	const [undo, setUndo] = useState<number | null>(null);
	const [more, setMore] = useState<Record<string, boolean>>({});
	const hidden = new Set(b?.hidden ?? []);
	const shown = (b?.bullets ?? []).map((x, i) => ({ x, i })).filter(({ i }) => !hidden.has(i));
	const cur = open !== null && b ? b.bullets[open] : null;
	return (
		<div className={`${h$.card} ${s.card}`}>
			<div className={h$.cardHead}>
				<h3 className={h$.cardTitle}>
					{b ? `Your brief for ${day(b.brief_date)}` : 'No brief yet today'}
				</h3>
			</div>
			{error ? <p className={s.error}>{error}</p> : null}
			{!v && !error ? <p className={h$.muted}>Loading your brief…</p> : null}
			{v && !b ? (
				<p className={h$.muted}>
					{busy
						? 'The Morning brief agent is writing your brief from your dashboards and open work…'
						: 'The Morning brief agent writes today’s brief from your dashboards and open work.'}
				</p>
			) : null}
			{v && !b && !busy ? (
				<button type="button" className={h$.glassBtn} onClick={onRefresh}>
					Write today’s brief
				</button>
			) : null}
			{v?.failed && !busy ? (
				<p className={s.error}>
					The last refresh failed{v.failed.error ? `: ${v.failed.error}` : '.'}
				</p>
			) : null}
			{b ? (
				<div className={s.sections}>
					<div className={s.counts} aria-label="Today at a glance">
						{(
							[
								['insight', 'Insights', 'Insights'],
								['attention', 'Actions', 'Actions'],
								['decision', 'Decision', 'Decisions'],
							] as const
						).map(([k, one, many]) => {
							// counted from the blocks shown: decisions are the blocks whose status asks for one
							const n =
								k === 'decision'
									? shown.filter(
											({ x }) =>
												/decision/i.test(x.status ?? '') ||
												x.kind === 'decide',
										).length
									: shown.filter(
											({ x }) => (SECTION_OF[x.kind] ?? 'attention') === k,
										).length;
							return (
								<div key={k} className={s.count}>
									<b>{String(n).padStart(2, '0')}</b>
									<span>{n === 1 ? one : many}</span>
								</div>
							);
						})}
					</div>
					{SECTIONS.map((sec) => {
						const items = shown.filter(
							({ x }) => (SECTION_OF[x.kind] ?? 'attention') === sec.id,
						);
						const all = !!more[sec.id];
						const rest = items.length - PER_SECTION;
						return items.length ? (
							<section key={sec.id} className={s.section} aria-label={sec.title}>
								<h4 className={s.sectionTitle}>{sec.title}</h4>
								{(() => {
									const row = ({ x, i }: (typeof items)[number]) => (
										<Block
											key={i}
											x={x}
											top={sec.id === 'top'}
											item={
												x.evidence
													.map((e) => rows.get(e))
													.find((e) => e?.source_type === 'WORK_ITEM') ??
												null
											}
											onOpen={() => setOpen(i)}
											onHide={() => {
												onHide?.(b.id, i, true);
												setUndo(i);
											}}
										/>
									);
									return (
										<>
											<ul className={s.bullets}>
												{items.slice(0, PER_SECTION).map(row)}
											</ul>
											{rest > 0 ? (
												<>
													<div
														className={`${s.extra} ${all ? s.extraOpen : ''}`}
													>
														<div className={s.extraInner}>
															<ul className={s.bullets}>
																{items.slice(PER_SECTION).map(row)}
															</ul>
														</div>
													</div>
													<button
														type="button"
														className={s.more}
														aria-expanded={all}
														aria-label={
															all ? 'Show fewer' : `Show ${rest} more`
														}
														onClick={() =>
															setMore((m) => ({
																...m,
																[sec.id]: !all,
															}))
														}
													>
														{all ? '−' : `+${rest}`}
													</button>
												</>
											) : null}
										</>
									);
								})()}
							</section>
						) : null;
					})}
					{undo !== null && hidden.has(undo) ? (
						<p className={s.meta}>
							Block removed from your Home ·{' '}
							<button
								type="button"
								className={s.undo}
								onClick={() => {
									onHide?.(b.id, undo, false);
									setUndo(null);
								}}
							>
								Undo
							</button>
						</p>
					) : null}
				</div>
			) : null}
			{cur ? (
				<InsightModal
					eyebrow={`Morning brief · ${KIND[cur.kind] ?? 'Note'}`}
					title={cur.title || KIND[cur.kind] || 'Note'}
					headline={cur.text}
					insights={(cur.why?.length ? cur.why : [cur.text]).map((t) => ({
						text: t,
						tone: KIND_TONE[cur.kind],
					}))}
					actions={(cur.next ?? []).map((t) => ({
						text: `${t} · proposal, a person decides`,
					}))}
					actionsTitle="Next step"
					buttons={[
						{ label: 'Close', onClick: () => setOpen(null) },
						{
							label: 'Remove from my Home',
							onClick: () => {
								onHide?.(b!.id, open!, true);
								setUndo(open);
								setOpen(null);
							},
						},
					]}
					below={
						<ul className={s.evidence}>
							{cur.evidence
								.map((i) => rows.get(i))
								.filter((e): e is BriefEvidence => !!e)
								.map((e) => (
									<li key={e.id}>
										{e.link ? (
											<Link href={e.link} scroll={false} data-no-translate>
												{e.statement}
											</Link>
										) : (
											<span data-no-translate>{e.statement}</span>
										)}
										{e.as_of ? (
											<span className={s.asOf}> · as of {day(e.as_of)}</span>
										) : null}
									</li>
								))}
						</ul>
					}
					onClose={() => setOpen(null)}
				/>
			) : null}
		</div>
	);
}
