'use client';

/* One calm control to move between dashboards: a round ← button, a short dash per dashboard (the organisation's
   curated ones grey, the person's own and the ones colleagues shared blue), the current one as a dark pill with its
   name, a round → button, and a separate round + that starts a new dashboard. The arrows and the ←/→ keys wrap around.
   On a phone the person's own dashboards fold into a "⋯" button that opens them as a list, so every dash left in the
   bar keeps a 44 px tap area. From 1024 px the bar sits in the top bar's row, between the logo and the avatar (owner,
   18 Nov 2026): it is drawn into AppTopBar's #ff-topbar-center; on a phone or tablet it stays where the page puts it. */

import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import styles from './packs.module.css';

export type SwitcherItem = {
	key: string;
	href: string;
	title: string;
	/** curated: the organisation's pack; own: made by the person or shared by a colleague */
	kind: 'curated' | 'own';
	/** shown in the tooltip, e.g. "Shared by Lina" */
	note?: string;
};

/** The top bar's centre slot while the screen is at least 1024 px wide, else null (the bar is drawn in place). */
function useTopBarSlot(): HTMLElement | null {
	const [slot, setSlot] = useState<HTMLElement | null>(null);
	useEffect(() => {
		const wide = window.matchMedia('(min-width: 1024px)');
		const pick = () =>
			setSlot(wide.matches ? document.getElementById('ff-topbar-center') : null);
		pick();
		wide.addEventListener('change', pick);
		return () => wide.removeEventListener('change', pick);
	}, []);
	return slot;
}

const inTopBar = (row: ReactNode, slot: HTMLElement | null) =>
	slot ? createPortal(row, slot) : row;

export function DashboardSwitcher({
	items,
	current,
	onNew,
	ready = true,
}: {
	items: SwitcherItem[];
	current: string | undefined;
	onNew?: () => void;
	/** kept for callers; the arrows only wait while the current dashboard is not in the list yet */
	ready?: boolean;
}) {
	const router = useRouter();
	const slot = useTopBarSlot();
	const pillRef = useRef<HTMLAnchorElement>(null);
	const keyed = useRef(false);
	const at = items.findIndex((i) => i.key === current);
	const [more, setMore] = useState(false);
	const moreRef = useRef<HTMLDivElement>(null);
	const folded = items.filter((i) => i.kind === 'own' && i.key !== current);
	useEffect(() => {
		if (!more) return;
		const away = (e: PointerEvent) =>
			!moreRef.current?.contains(e.target as Node) && setMore(false);
		const esc = (e: globalThis.KeyboardEvent) => e.key === 'Escape' && setMore(false);
		window.addEventListener('pointerdown', away);
		window.addEventListener('keydown', esc);
		return () => {
			window.removeEventListener('pointerdown', away);
			window.removeEventListener('keydown', esc);
		};
	}, [more]);

	const go = (by: -1 | 1) => {
		// the current dashboard not in the list yet (its list is loading): stay put rather than jump to the first
		if (items.length < 2 || (at < 0 && !ready)) return;
		const from = at < 0 ? (by === 1 ? -1 : 0) : at;
		const next = items[(from + by + items.length) % items.length];
		setMore(false);
		// the screen slides the way the arrow points (PageTransition)
		router.push(next.href, {
			scroll: false,
			transitionTypes: [by === 1 ? 'nav-forward' : 'nav-back'],
		});
	};

	// after a keyboard move, keep the focus on the dashboard that is now current
	useEffect(() => {
		if (keyed.current) {
			keyed.current = false;
			pillRef.current?.focus();
		}
	}, [current]);

	const onKey = (e: KeyboardEvent<HTMLElement>) => {
		if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
		e.preventDefault();
		keyed.current = true;
		go(e.key === 'ArrowLeft' ? -1 : 1);
	};

	const tip = (i: SwitcherItem) => (i.note ? `${i.title} · ${i.note}` : i.title);

	return inTopBar(
		<div className={styles.switchRow}>
			<nav className={styles.switcher} aria-label="Dashboards" onKeyDown={onKey}>
				<button
					type="button"
					className={styles.switchArrow}
					aria-label="Previous dashboard"
					onClick={() => go(-1)}
					disabled={items.length < 2 || (at < 0 && !ready)}
				>
					<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
						<path
							d="M10 3 5 8l5 5"
							fill="none"
							stroke="currentColor"
							strokeWidth="1.8"
							strokeLinecap="round"
							strokeLinejoin="round"
						/>
					</svg>
				</button>
				<ul className={styles.switchTrack}>
					{items.map((i) =>
						i.key === current ? (
							<li key={i.key} className={styles.switchPillItem}>
								<Link
									ref={pillRef}
									href={i.href}
									scroll={false}
									className={styles.switchPill}
									aria-current="page"
									title={tip(i)}
								>
									{i.title}
								</Link>
							</li>
						) : (
							<li
								key={i.key}
								className={
									i.kind === 'own'
										? `${styles.switchDashItem} ${styles.switchFoldable}`
										: styles.switchDashItem
								}
							>
								<Link
									href={i.href}
									scroll={false}
									transitionTypes={[
										items.findIndex((x) => x.key === i.key) > at
											? 'nav-forward'
											: 'nav-back',
									]}
									className={
										i.kind === 'own'
											? `${styles.switchDash} ${styles.switchDashOwn}`
											: styles.switchDash
									}
									aria-label={i.title}
									title={tip(i)}
								/>
							</li>
						),
					)}
				</ul>
				{folded.length > 0 && (
					<div className={styles.switchMoreWrap} ref={moreRef}>
						<button
							type="button"
							className={styles.switchMore}
							aria-label={`Your dashboards (${folded.length})`}
							aria-expanded={more}
							aria-haspopup="true"
							onClick={() => setMore((m) => !m)}
						>
							<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
								<circle cx="3" cy="8" r="1.4" fill="currentColor" />
								<circle cx="8" cy="8" r="1.4" fill="currentColor" />
								<circle cx="13" cy="8" r="1.4" fill="currentColor" />
							</svg>
						</button>
						{more && (
							<ul className={styles.switchSheet} aria-label="Your dashboards">
								{folded.map((i) => (
									<li key={i.key}>
										<Link
											href={i.href}
											scroll={false}
											onClick={() => setMore(false)}
										>
											<span>{i.title}</span>
											{i.note && <small>{i.note}</small>}
										</Link>
									</li>
								))}
							</ul>
						)}
					</div>
				)}
				<button
					type="button"
					className={styles.switchArrow}
					aria-label="Next dashboard"
					onClick={() => go(1)}
					disabled={items.length < 2 || (at < 0 && !ready)}
				>
					<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
						<path
							d="m6 3 5 5-5 5"
							fill="none"
							stroke="currentColor"
							strokeWidth="1.8"
							strokeLinecap="round"
							strokeLinejoin="round"
						/>
					</svg>
				</button>
			</nav>
			{onNew && (
				<button
					type="button"
					className={styles.switchNew}
					aria-label="New dashboard"
					title="New dashboard"
					onClick={onNew}
				>
					<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
						<path
							d="M8 3v10M3 8h10"
							fill="none"
							stroke="currentColor"
							strokeWidth="1.8"
							strokeLinecap="round"
						/>
					</svg>
				</button>
			)}
		</div>,
		slot,
	);
}
