'use client';

/* The insight cards of Home in one calm look: a short title with a round ↗ button, a quiet tag, one accent line, a
   sentence or two, and the rows it rests on. The AI cards are stored analyses of dashboard tiles (Home never asks a
   model); ↗ opens the same purple Analyse pop-up the dashboard opens. While no analysis is stored, the code-written
   movements of the headline figures stand in, with their derivation behind ⓘ. Info is the ⓘ disclosure every Home
   card uses for "how this is counted". */

import Link from 'next/link';
import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { AnalyseModal, scopeLine } from '@/components/packs/PackAnalysis';
import { getJson, type Glossary, type Target, type Tile } from '@/components/packs/tiles';
import { asOfDay } from '@/components/home/titles';
import type { AiCard, MovementCard } from './types';
import h$ from '@/components/home/home.module.css';
import s from './insightCards.module.css';
import { plainError } from '@/lib/failText';

/* ------------------------------------------------------------------------------------------------ ⓘ disclosure */

/** ⓘ copy starts with the definition itself, never with "Derived:". */
const sentence = (t: string) => {
	const x = t.replace(/^derived:\s*/i, '').trim();
	return x ? x[0]!.toUpperCase() + x.slice(1) : x;
};

type Pos = { left: number; width: number; top?: number; bottom?: number };

/** A small ⓘ button; its text shows on hover, focus or click, and screen readers hear it as the description. */
export function Info({
	text: raw,
	label = 'How this is counted',
}: {
	text: string;
	label?: string;
}) {
	const text = sentence(raw);
	const id = useId();
	const btn = useRef<HTMLButtonElement>(null);
	const [pos, setPos] = useState<Pos | null>(null);
	const [pinned, setPinned] = useState(false);

	const show = () => {
		const r = btn.current?.getBoundingClientRect();
		if (!r) return;
		const vw = window.innerWidth;
		const width = Math.min(280, vw - 32);
		const left = Math.max(16, Math.min(r.left - 12, vw - width - 16));
		setPos(
			r.bottom > window.innerHeight * 0.7
				? { left, width, bottom: window.innerHeight - r.top + 6 }
				: { left, width, top: r.bottom + 6 },
		);
	};
	const hide = () => {
		setPos(null);
		setPinned(false);
	};

	// while open: Escape, a scroll, a resize or a tap elsewhere closes it (it is placed once, where the button was)
	const isOpen = pos !== null;
	useEffect(() => {
		if (!isOpen) return;
		const close = () => {
			setPos(null);
			setPinned(false);
		};
		const onKey = (e: KeyboardEvent) => e.key === 'Escape' && close();
		const onDown = (e: PointerEvent) => {
			if (!btn.current?.contains(e.target as Node)) close();
		};
		window.addEventListener('scroll', close, true);
		window.addEventListener('resize', close);
		window.addEventListener('keydown', onKey);
		document.addEventListener('pointerdown', onDown, true);
		return () => {
			window.removeEventListener('scroll', close, true);
			window.removeEventListener('resize', close);
			window.removeEventListener('keydown', onKey);
			document.removeEventListener('pointerdown', onDown, true);
		};
	}, [isOpen]);

	return (
		<span
			className={s.info}
			onPointerEnter={(e) => e.pointerType === 'mouse' && show()}
			onPointerLeave={(e) => e.pointerType === 'mouse' && !pinned && setPos(null)}
		>
			<button
				ref={btn}
				type="button"
				className={s.infoBtn}
				aria-label={label}
				aria-describedby={id}
				data-open={pos ? 'true' : undefined}
				onFocus={show}
				onBlur={hide}
				onClick={(e) => {
					e.preventDefault();
					e.stopPropagation();
					if (pinned) hide();
					else {
						show();
						setPinned(true);
					}
				}}
			>
				<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
					<circle
						cx="8"
						cy="8"
						r="6.5"
						fill="none"
						stroke="currentColor"
						strokeWidth="1.3"
					/>
					<path
						d="M8 7.2v4"
						stroke="currentColor"
						strokeWidth="1.4"
						strokeLinecap="round"
					/>
					<circle cx="8" cy="4.9" r="0.85" fill="currentColor" />
				</svg>
			</button>
			<span id={id} className={s.srOnly}>
				{text}
			</span>
			{pos
				? createPortal(
						<span
							className={s.pop}
							aria-hidden="true"
							style={{
								left: pos.left,
								width: pos.width,
								top: pos.top,
								bottom: pos.bottom,
							}}
						>
							{text}
						</span>,
						document.body,
					)
				: null}
		</span>
	);
}

/* ------------------------------------------------------------------------------------------------ the card */

export type Chip = { key: string; label: string; href?: string };

export type Expand =
	| { label: string; href: string }
	| {
			label: string;
			onClick: (el: HTMLButtonElement) => void;
			busy?: boolean;
			disabled?: boolean;
	  };

/** One insight card: title and ↗, tag, accent line, body, evidence chips, an optional quiet note. */
export function InsightCardView({
	title,
	tag,
	headline,
	body,
	evidence = [],
	evidenceOpen,
	asOf,
	when,
	info,
	infoLabel,
	note,
	error,
	expand,
	ai = false,
	children,
}: {
	title: string;
	tag?: string;
	headline?: string;
	body?: string;
	evidence?: Chip[];
	/** the rows behind the card, as one "Evidence (n)" control that opens them (never raw ids on the card's face) */
	evidenceOpen?: {
		count: number;
		sources?: string;
		href?: string;
		onClick?: (el: HTMLElement) => void;
	};
	/** the day the card's figures are as of: "31 Oct 2026" */
	asOf?: string | null;
	/** the period and date in words ("Year to date to 31 Oct 2026"); shown instead of asOf when given */
	when?: string | null;
	/** the rule or derivation behind the card, shown behind ⓘ */
	info?: string;
	infoLabel?: string;
	note?: string;
	error?: string;
	expand?: Expand;
	/** written by the model (from the rows, every figure checked): marked ✦ like Analyse */
	ai?: boolean;
	children?: ReactNode;
}) {
	const titleId = useId();
	return (
		<article className={s.card} aria-labelledby={titleId}>
			<div className={s.head}>
				<span className={s.titleRow}>
					<h3 id={titleId} className={s.title} data-no-translate>
						{title}
					</h3>
					{info ? <Info text={info} label={infoLabel} /> : null}
				</span>
				{expand ? <ExpandButton x={expand} /> : null}
			</div>
			{headline ? (
				<p className={s.headline} data-no-translate>
					{headline}
				</p>
			) : null}
			{/* at rest only the title and the key finding; the rest opens on hover or focus (owner, 18 Nov 2026) */}
			<div className={headline ? s.more : s.moreOpen}>
				<div>
					{tag || ai ? (
						<span className={s.tag} data-no-translate>
							{ai ? (
								<>
									<span className={s.aiMark} aria-hidden="true">
										✦
									</span>
									<span className={s.srOnly}>AI analysis: </span>
								</>
							) : null}
							{tag}
						</span>
					) : null}
					{body ? (
						<p className={s.body} data-no-translate>
							{body}
						</p>
					) : null}
					{children}
					{evidence.length > 0 && (
						<div className={s.evidence}>
							<span className={s.evLabel}>Evidence</span>
							{evidence.slice(0, 3).map((e) =>
								e.href ? (
									<Link
										key={e.key}
										href={e.href}
										className={s.chip}
										data-no-translate
									>
										{e.label}
									</Link>
								) : (
									<span key={e.key} className={s.chip} data-no-translate>
										{e.label}
									</span>
								),
							)}
						</div>
					)}
					{evidenceOpen && evidenceOpen.count > 0 ? (
						<div className={s.evidence}>
							{evidenceOpen.href ? (
								<Link
									href={evidenceOpen.href}
									className={s.chip}
									scroll={false}
									title={evidenceOpen.sources}
								>
									Evidence ({evidenceOpen.count})
								</Link>
							) : (
								<button
									type="button"
									className={`${s.chip} ${s.chipBtn}`}
									title={evidenceOpen.sources}
									onClick={(e) => evidenceOpen.onClick?.(e.currentTarget)}
								>
									Evidence ({evidenceOpen.count})
								</button>
							)}
							{evidenceOpen.sources ? (
								<span className={s.evLabel} data-no-translate>
									{evidenceOpen.sources}
								</span>
							) : null}
						</div>
					) : null}
					{when ? (
						<p className={s.note}>{when}</p>
					) : asOf ? (
						<p className={s.note}>As of {asOf}</p>
					) : null}
					{note ? <p className={s.note}>{note}</p> : null}
				</div>
			</div>
			{error ? (
				<p className={s.error} role="alert">
					{error}
				</p>
			) : null}
		</article>
	);
}

function ExpandButton({ x }: { x: Expand }) {
	if ('href' in x)
		return (
			<Link href={x.href} className={s.expand} aria-label={x.label} scroll={false}>
				<span aria-hidden="true">↗</span>
			</Link>
		);
	return (
		<button
			type="button"
			className={s.expand}
			aria-label={x.label}
			aria-busy={x.busy || undefined}
			disabled={x.disabled}
			onClick={(e) => x.onClick(e.currentTarget)}
		>
			{x.busy ? (
				<span className={s.spin} aria-hidden="true" />
			) : (
				<span aria-hidden="true">↗</span>
			)}
		</button>
	);
}

/** "Show all n" / "Show fewer" under a capped list. */
export function ShowAll({
	shown,
	total,
	open,
	onToggle,
}: {
	shown: number;
	total: number;
	open: boolean;
	onToggle: () => void;
}) {
	if (total <= shown && !open) return null;
	return (
		<button type="button" className={s.showAll} aria-expanded={open} onClick={onToggle}>
			{open ? 'Show fewer' : `Show all ${total}`}
		</button>
	);
}

/* ------------------------------------------------------------------------------------------------ Analyse pop-up */

type Dash = {
	id: string;
	title: string;
	period: string;
	windows: Record<string, string>;
	tiles: Tile[];
	glossary: Glossary[];
	targets: Target[];
	tenant?: { display_name?: string };
	filter_labels?: { id: string; label: string; all_label: string }[];
};

type Opened = { dash: Dash; tile: Tile; kpis?: Tile };

/** Load a dashboard at its default view and open the Analyse pop-up of one tile (the headline figures when none). */
function useAnalyse() {
	const [busy, setBusy] = useState<string | null>(null);
	const [error, setError] = useState<{ key: string; message: string } | null>(null);
	const [opened, setOpened] = useState<Opened | null>(null);
	const trigger = useRef<HTMLElement | null>(null);

	const open = async (
		key: string,
		dashId: string,
		tileId: string | null,
		period: string | null,
		el: HTMLElement,
	) => {
		trigger.current = el;
		setBusy(key);
		setError(null);
		try {
			const q = period ? `?${new URLSearchParams({ period })}` : '';
			const dash = await getJson<Dash>(
				`/api/packs/dashboards/${encodeURIComponent(dashId)}${q}`,
			);
			const kpis = dash.tiles.find((t) => t.type === 'kpis');
			const tile = tileId ? dash.tiles.find((t) => (t.key ?? t.id) === tileId) : kpis;
			if (!tile || !tile.rows?.length)
				throw new Error('This tile has no rows to analyse for this period.');
			setOpened({ dash, tile, kpis });
		} catch (e) {
			setError({ key, message: plainError(e) });
		} finally {
			setBusy(null);
		}
	};

	const close = () => {
		setOpened(null);
		trigger.current?.focus();
	};

	const modal = opened ? (
		<AnalyseModal
			look="glass"
			dashId={opened.dash.id}
			tile={opened.tile}
			kpis={opened.kpis}
			targets={opened.dash.targets ?? []}
			glossary={opened.dash.glossary ?? []}
			period={opened.dash.period}
			filters=""
			scope={scopeLine(
				opened.dash.tenant?.display_name,
				(opened.dash.filter_labels ?? []).map((f) => f.all_label).join(' · '),
				opened.dash.windows,
			)}
			onClose={close}
		/>
	) : null;

	return { open, busy, error, modal };
}

/** The AI cards (stored analyses), else the movements of the headline figures; ↗ opens the Analyse pop-up. */
export function DashboardInsightCards({
	ai,
	movement,
}: {
	ai: AiCard[];
	movement: MovementCard[];
}) {
	const { open, busy, error, modal } = useAnalyse();
	return (
		<>
			{ai.map((c) => (
				<InsightCardView
					key={c.id}
					ai
					title={c.title}
					tag={c.tag}
					headline={c.headline}
					body={c.body}
					evidenceOpen={{
						count: c.evidence.length,
						sources: `${c.dashboard_title} · ${c.tile_title}`,
						onClick: (el) => void open(c.id, c.dashboard_id, c.tile_id, c.period, el),
					}}
					when={periodLine(c.period, c.as_of)}
					note={
						busy === c.id
							? 'Opening the analysis…'
							: c.data_changed
								? 'The data has changed since this analysis.'
								: undefined
					}
					error={error?.key === c.id ? error.message : undefined}
					expand={{
						label: `Open the analysis of ${c.title}`,
						busy: busy === c.id,
						disabled: busy !== null,
						onClick: (el) => void open(c.id, c.dashboard_id, c.tile_id, c.period, el),
					}}
				/>
			))}
			{movement.map((m) => {
				const key = `move:${m.tile}:${m.headline}`;
				return (
					<InsightCardView
						key={key}
						title={m.tile_name}
						tag="Headline figures"
						body={m.headline}
						info={m.derived}
						evidenceOpen={{ count: 1, sources: m.tile_name, href: m.href }}
						note={busy === key ? 'Opening the analysis…' : undefined}
						error={error?.key === key ? error.message : undefined}
						expand={{
							label: `Open the analysis of ${m.tile_name}`,
							busy: busy === key,
							disabled: busy !== null,
							onClick: (el) => void open(key, m.tile, null, null, el),
						}}
					/>
				);
			})}
			{modal}
		</>
	);
}

/* the dashboard period an analysis was read for, in words (screen audit 20 Nov 2026: figures without a period) */
const PERIOD_WORD: Record<string, string> = {
	ytd: 'year to date',
	qtd: 'quarter to date',
	mtd: 'month',
	mom: 'month',
	month: 'month',
	quarter: 'quarter',
	year: 'year',
	ltm: 'last twelve months',
};

/** "Year to date to 31 Oct 2026" from the card's period and as-of date; "As of …" when the period has no word. */
export function periodLine(
	period: string | null | undefined,
	asOf: string | null | undefined,
): string | null {
	const day = asOfDay(asOf ?? period);
	const word = period ? PERIOD_WORD[period.toLowerCase()] : undefined;
	if (word && day) return `${word.charAt(0).toUpperCase()}${word.slice(1)} to ${day}`;
	return day ? `As of ${day}` : null;
}

/** An AI card that carries a finding (an analysis with nothing found is never promoted to the hero). */
export const hasFinding = (c: AiCard) =>
	(c as AiCard & { has_findings?: boolean }).has_findings ?? Boolean(c.body?.trim());

/** The orange hero of Home: the most severe stored AI finding; a click opens its Analyse pop-up in the middle. */
export function AiHero({ card }: { card: AiCard }) {
	const { open, busy, error, modal } = useAnalyse();
	const when = periodLine(card.period, card.as_of);
	return (
		<>
			<button
				type="button"
				className={`${h$.hero} ${h$.heroOrange} ${s.heroBtn}`}
				aria-label={`Open the analysis of ${card.title}: ${card.headline}`}
				aria-busy={busy === card.id || undefined}
				disabled={busy !== null}
				onClick={(e) =>
					void open(
						card.id,
						card.dashboard_id,
						card.tile_id,
						card.period,
						e.currentTarget,
					)
				}
			>
				<span className={h$.heroLabel} data-no-translate>
					{card.tag}
				</span>
				<span className={h$.heroArrow} aria-hidden="true">
					{busy === card.id ? <span className={s.spin} /> : '↗'}
				</span>
				<span className={h$.heroText} data-no-translate>
					{card.headline}
				</span>
				<span className={h$.heroSub} data-no-translate>
					{card.title}
					{when ? ` · ${when.charAt(0).toLowerCase()}${when.slice(1)}` : ''}
				</span>
				{error?.key === card.id ? (
					<span className={h$.heroSub} role="alert">
						{error.message}
					</span>
				) : null}
			</button>
			{modal}
		</>
	);
}
