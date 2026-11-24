'use client';

/* The Cockpit (spec §3.3) as a pop-up over the page it was opened from (Home, Work, a task card), in the style of
   the reference decision dialog: an eyebrow saying what is decided and who decides, the step as the title, the
   process under it, then the item. Your queue, one item at a time: previous and next, a horizontal swipe or the arrow
   keys only move through it — nothing is approved by moving. "Discuss with AI" widens the pop-up and opens the
   task's Chief of Staff beside the item (about 60/40, resizable on a desk; switchable panels on a phone, where the pop-up is
   a full-height sheet). Focus stays inside, Escape closes, and focus returns to what opened it. The pop-up's state
   lives in the URL (?cockpit=<item>), so a reload or a shared link opens it again. */

import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { createPortal } from 'react-dom';
import { itemLine, titleParts } from '@/components/home/titles';
import type { Tab } from './ContextPanel';
import { Sidekick } from './Sidekick';
import { workApi } from './api';
import type { QueueEntry, StepView, WorkItem } from './types';
import { ErrorBox, MODULE_LABEL, TYPE_LABEL, humanize } from './ui';
import { WorkFocus } from './WorkFocus';
import styles from './work.module.css';

const typing = (el: Element | null) =>
	!!el &&
	(el.closest('input, textarea, select, [contenteditable="true"]') !== null ||
		(el as HTMLElement).isContentEditable);

const ROLE_WORD: Record<string, string> = {
	decision: 'Decision',
	approval: 'Approval',
	form: 'Form',
	review: 'Review',
};

/** Open and close the Cockpit pop-up from anywhere: it is a URL parameter of the current page. */
export function useCockpit() {
	const router = useRouter();
	const pathname = usePathname();
	const search = useSearchParams();
	const open = useCallback(
		(itemId?: string | null, opts: { ai?: boolean } = {}) => {
			const p = new URLSearchParams(search.toString());
			p.set('cockpit', itemId || '1');
			if (opts.ai) p.set('ai', '1');
			router.push(`${pathname}?${p}`, { scroll: false });
		},
		[router, pathname, search],
	);
	const close = useCallback(() => {
		const p = new URLSearchParams(search.toString());
		for (const k of ['cockpit', 'ai', 'tab']) p.delete(k);
		router.replace(p.toString() ? `${pathname}?${p}` : pathname, { scroll: false });
	}, [router, pathname, search]);
	const param = search.get('cockpit');
	return { open, close, isOpen: !!param, item: param && param !== '1' ? param : null };
}

/** The pop-up, rendered by a page when ?cockpit= is set. */
export function CockpitHost({ onChanged }: { onChanged?: () => void }) {
	const { isOpen, item, close } = useCockpit();
	// a portal needs the browser's document: render after hydration
	const mounted = useSyncExternalStore(
		() => () => undefined,
		() => true,
		() => false,
	);
	if (!isOpen || !mounted) return null;
	return <CockpitDialog initialItem={item} onClose={close} onChanged={onChanged} />;
}

function CockpitDialog({
	initialItem,
	onClose,
	onChanged,
}: {
	initialItem: string | null;
	onClose: () => void;
	onChanged?: () => void;
}) {
	const router = useRouter();
	const pathname = usePathname();
	const search = useSearchParams();
	const scope = search.get('scope') ?? 'mine';
	const [queue, setQueue] = useState<QueueEntry[] | null>(null);
	const [error, setError] = useState<unknown>(null);
	const [current, setCurrent] = useState<string | null>(initialItem);
	const [ai, setAi] = useState(search.get('ai') === '1');
	const [tab, setTab] = useState<Tab>((search.get('tab') as Tab) ?? 'context');
	const [highlight, setHighlight] = useState<string | null>(null);
	const [left, setLeft] = useState(61);
	const [mobilePane, setMobilePane] = useState<'task' | 'ai'>('task');
	const [refresh, setRefresh] = useState(0);
	const [head, setHead] = useState<{ item: WorkItem; step: StepView | null } | null>(null);
	const touch = useRef<{ x: number; y: number } | null>(null);
	const splitRef = useRef<HTMLDivElement>(null);
	const box = useRef<HTMLDivElement>(null);

	const loadQueue = useCallback(() => {
		workApi
			.queue({ scope })
			.then((d) => {
				setQueue(d.queue);
				setError(null);
				setCurrent((c) => c ?? d.queue[0]?.id ?? null);
			})
			.catch(setError);
	}, [scope]);
	useEffect(loadQueue, [loadQueue]);

	const idx = queue && current ? queue.findIndex((q) => q.id === current) : -1;
	const total = queue?.length ?? 0;

	// the URL mirrors what is open, so a reload or a shared link comes back to it
	useEffect(() => {
		const p = new URLSearchParams(search.toString());
		p.set('cockpit', current ?? '1');
		if (ai) p.set('ai', '1');
		else p.delete('ai');
		p.set('tab', tab);
		router.replace(`${pathname}?${p}`, { scroll: false });
		// eslint-disable-next-line react-hooks/exhaustive-deps -- the URL follows the view, never the other way round
	}, [current, ai, tab]);

	const go = useCallback(
		(d: number) => {
			if (!queue?.length) return;
			const i = idx < 0 ? 0 : Math.min(queue.length - 1, Math.max(0, idx + d));
			setCurrent(queue[i]!.id);
			setHighlight(null);
			setHead(null);
		},
		[queue, idx],
	);

	// focus stays inside; Escape closes (unless a dialog inside is open); focus goes back to what opened it
	useEffect(() => {
		const back = document.activeElement as HTMLElement | null;
		box.current?.querySelector<HTMLElement>('[data-autofocus]')?.focus();
		const key = (e: KeyboardEvent) => {
			const inner = document.querySelectorAll('[role="dialog"]').length > 1;
			if (e.key === 'Escape' && !inner) {
				e.stopPropagation();
				if (ai) setAi(false);
				else onClose();
				return;
			}
			if (e.key === 'Tab' && box.current && !inner) {
				const f = [
					...box.current.querySelectorAll<HTMLElement>(
						'button:not([disabled]), a[href], input, select, textarea, [tabindex="0"]',
					),
				];
				if (!f.length) return;
				if (e.shiftKey && document.activeElement === f[0]) {
					e.preventDefault();
					f[f.length - 1]!.focus();
				} else if (!e.shiftKey && document.activeElement === f[f.length - 1]) {
					e.preventDefault();
					f[0]!.focus();
				}
				return;
			}
			if (e.metaKey || e.ctrlKey || e.altKey || inner || typing(document.activeElement))
				return;
			if (e.key === 'ArrowRight') go(1);
			else if (e.key === 'ArrowLeft') go(-1);
		};
		document.addEventListener('keydown', key, true);
		const overflow = document.body.style.overflow;
		document.body.style.overflow = 'hidden';
		return () => {
			document.removeEventListener('keydown', key, true);
			document.body.style.overflow = overflow;
			back?.focus?.();
		};
	}, [go, ai, onClose]);

	const onCite = (evidenceId: string) => {
		setTab('evidence');
		setHighlight(evidenceId);
		setMobilePane('task');
	};

	const drag = (e: React.PointerEvent<HTMLButtonElement>) => {
		const rect = splitRef.current?.getBoundingClientRect();
		if (!rect) return;
		e.currentTarget.setPointerCapture(e.pointerId);
		const move = (ev: PointerEvent) =>
			setLeft(Math.min(75, Math.max(45, ((ev.clientX - rect.left) / rect.width) * 100)));
		const up = () => {
			window.removeEventListener('pointermove', move);
			window.removeEventListener('pointerup', up);
		};
		window.addEventListener('pointermove', move);
		window.addEventListener('pointerup', up);
	};

	const it = head?.item;
	const parts = it ? titleParts(it.title) : [];
	const roleLabel = it?.assignee_role ? humanize(it.assignee_role) : null;
	const eyebrow = it
		? [
				ROLE_WORD[it.type] ?? TYPE_LABEL[it.type] ?? it.type,
				it.module_id ? (MODULE_LABEL[it.module_id] ?? it.module_id) : null,
				roleLabel ? `${roleLabel} decides` : null,
			]
				.filter(Boolean)
				.join(' · ')
		: 'Focus mode';
	const position = queue
		? idx >= 0
			? `${idx + 1} of ${total}`
			: total
				? `Outside your queue · ${total} queued`
				: 'Your queue is empty'
		: 'Loading…';

	return createPortal(
		<div
			className={styles.cpScrim}
			onMouseDown={(e) => e.target === e.currentTarget && onClose()}
		>
			<div
				ref={box}
				role="dialog"
				aria-modal="true"
				aria-labelledby="cp-title"
				className={`${styles.cpDialog} ${ai ? styles.cpWide : ''} ${queue && queue.length > 1 ? styles.cpHasQueue : ''}`}
			>
				<header className={styles.cpHead}>
					<div className={styles.listMain}>
						<span className={styles.h2}>
							Focus mode · {position}
							{it ? ` · ${eyebrow}` : ''}
						</span>
						<h2 id="cp-title" className={styles.cpTitle} data-no-translate>
							{parts[0] ?? 'Your queue'}
						</h2>
						{parts.length > 1 && (
							<span className={styles.small} data-no-translate>
								{parts.slice(1).join(' · ')}
								{head?.step ? ` · ${head.step.process.template}` : ''}
							</span>
						)}
					</div>
					<div className={styles.cpTools}>
						<button
							type="button"
							className={styles.roundSm}
							aria-label="Previous item"
							disabled={idx <= 0}
							onClick={() => go(-1)}
						>
							‹
						</button>
						<button
							type="button"
							className={styles.roundSm}
							aria-label="Next item"
							disabled={!queue || idx >= total - 1}
							onClick={() => go(1)}
						>
							›
						</button>
						<button
							type="button"
							className={ai ? styles.primary : styles.ghost}
							aria-pressed={ai}
							onClick={() => {
								setAi((x) => !x);
								setMobilePane('ai');
							}}
						>
							Discuss with AI
						</button>
						<button
							type="button"
							className={styles.roundSm}
							aria-label="Close Focus mode"
							onClick={onClose}
							data-autofocus
						>
							✕
						</button>
					</div>
				</header>
				<p className="sr-only" aria-live="polite">
					{it ? `Item ${idx + 1} of ${total}: ${it.title}` : ''}
				</p>
				{ai && (
					<div
						className={`${styles.mobileSwitch} ${styles.seg}`}
						role="radiogroup"
						aria-label="Show"
						style={{ margin: '8px 14px 0', alignSelf: 'flex-start' }}
					>
						{(['task', 'ai'] as const).map((p) => (
							<button
								key={p}
								type="button"
								role="radio"
								aria-checked={mobilePane === p}
								className={mobilePane === p ? styles.segOn : styles.segBtn}
								onClick={() => setMobilePane(p)}
							>
								{p === 'task' ? 'Task and evidence' : 'AI'}
							</button>
						))}
					</div>
				)}
				<ErrorBox error={error} />
				<div
					ref={splitRef}
					className={`${styles.split} ${styles.cpBody} ${ai ? styles.splitOpen : ''}`}
					style={{ ['--left' as string]: `${left}%` }}
				>
					<div
						className={`${styles.pane} ${ai && mobilePane === 'ai' ? styles.paneHidden : ''}`}
						onTouchStart={(e) => {
							const t = e.touches[0]!;
							touch.current = { x: t.clientX, y: t.clientY };
						}}
						onTouchEnd={(e) => {
							const s = touch.current;
							touch.current = null;
							if (!s || typing(e.target as Element)) return;
							const t = e.changedTouches[0]!;
							const dx = t.clientX - s.x;
							if (Math.abs(dx) > 80 && Math.abs(t.clientY - s.y) < 50)
								go(dx < 0 ? 1 : -1);
						}}
					>
						{current ? (
							<WorkFocus
								itemId={current}
								compact
								aiOpen={ai}
								onToggleAi={() => {
									setAi((x) => !x);
									setMobilePane('ai');
								}}
								onDecided={() => {
									loadQueue();
									onChanged?.();
								}}
								onLoaded={(item, step) => setHead({ item, step })}
								onNext={
									queue && idx < total - 1
										? () => {
												go(1);
												setRefresh((x) => x + 1);
											}
										: undefined
								}
								onClose={onClose}
								tab={tab}
								onTab={setTab}
								highlight={highlight}
								refreshKey={refresh}
							/>
						) : (
							queue && (
								<div className={styles.empty}>
									Nothing waits for you right now. New work appears here when it
									is assigned to you or your role.
								</div>
							)
						)}
					</div>
					{ai && (
						<button
							type="button"
							className={styles.gutter}
							aria-label="Resize the discussion"
							onPointerDown={drag}
							onKeyDown={(e) => {
								if (e.key === 'ArrowLeft') setLeft((l) => Math.max(45, l - 3));
								if (e.key === 'ArrowRight') setLeft((l) => Math.min(75, l + 3));
							}}
						/>
					)}
					{ai && current && (
						<div
							className={mobilePane === 'task' ? styles.paneHidden : undefined}
							style={{ minHeight: 0 }}
						>
							<Sidekick
								itemId={current}
								onCite={onCite}
								onClose={() => setAi(false)}
								onAlternative={() => undefined}
								canAlternative={false}
							/>
						</div>
					)}
				</div>
				{queue && queue.length > 1 && (
					<nav className={`${styles.thumbs} ${styles.cpQueue}`} aria-label="Queue">
						{queue.map((q, i) => (
							<button
								key={q.id}
								type="button"
								className={q.id === current ? styles.thumbOn : styles.thumb}
								aria-current={q.id === current ? 'true' : undefined}
								onClick={() => {
									setCurrent(q.id);
									setHead(null);
								}}
								title={itemLine(q.title)}
							>
								{i + 1}. {itemLine(q.title)}
							</button>
						))}
					</nav>
				)}
			</div>
		</div>,
		document.body,
	);
}
