'use client';

/* The grid of a dashboard a person made: 12 columns on a wide screen, one column on a phone (in reading order).
   In edit mode the owner drags a tile by its handle to move it and drags its corner to resize it; both snap to the
   columns and rows, other tiles make room and close gaps, and the new places are saved on release. The handle also
   works from the keyboard: arrows move the tile, Shift + arrows resize it. No library: plain CSS grid and pointer
   events, which keeps React 19 and the classic look. */

import {
	useCallback,
	useEffect,
	useRef,
	useState,
	type KeyboardEvent,
	type PointerEvent,
	type ReactNode,
} from 'react';
import styles from './grid.module.css';

export type Box = { x: number; y: number; w: number; h: number };
export type Layout = Record<string, Box>;

export const COLS = 12;
export const ROW_PX = 56;
export const GAP_PX = 12;
const H_MAX = 16;
const MIN_W = 2;
const MIN_H = 2;

const overlaps = (a: Box, b: Box) =>
	a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

export function clamp(b: Box): Box {
	const w = Math.max(MIN_W, Math.min(COLS, Math.round(b.w)));
	const h = Math.max(MIN_H, Math.min(H_MAX, Math.round(b.h)));
	return {
		x: Math.max(0, Math.min(COLS - w, Math.round(b.x))),
		y: Math.max(0, Math.round(b.y)),
		w,
		h,
	};
}

/** Reading order of a layout: top to bottom, then left to right. */
export const readingOrder = (layout: Layout, keys: string[]) =>
	[...keys].sort(
		(a, b) =>
			(layout[a]?.y ?? 0) - (layout[b]?.y ?? 0) || (layout[a]?.x ?? 0) - (layout[b]?.x ?? 0),
	);

/** Put `key` at `box`; tiles it lands on move down, then every tile rises as far as it can (no gaps, no overlap). */
export function resolve(layout: Layout, key: string, box: Box): Layout {
	const placed: Layout = { [key]: clamp(box) };
	const others = readingOrder(
		layout,
		Object.keys(layout).filter((k) => k !== key),
	);
	for (const k of others) {
		const b = { ...layout[k] };
		for (;;) {
			const hit = Object.values(placed).filter((p) => overlaps(p, b));
			if (!hit.length) break;
			b.y = Math.max(...hit.map((p) => p.y + p.h));
		}
		placed[k] = b;
	}
	return compact(placed);
}

export function compact(layout: Layout): Layout {
	const out: Layout = {};
	for (const k of readingOrder(layout, Object.keys(layout))) {
		const b = { ...layout[k] };
		while (b.y > 0 && !Object.values(out).some((p) => overlaps(p, { ...b, y: b.y - 1 })))
			b.y -= 1;
		while (Object.values(out).some((p) => overlaps(p, b))) b.y += 1;
		out[k] = b;
	}
	return out;
}

type Drag = {
	key: string;
	mode: 'move' | 'resize';
	start: Box;
	px: number;
	py: number;
	id: number;
};

export function DashboardGrid({
	items,
	layout,
	editing,
	onLayout,
	label,
}: {
	/** each tile with its key, its title (for the handle's name) and what to draw */
	items: { key: string; title: string; render: (handle: ReactNode) => ReactNode }[];
	layout: Layout;
	editing: boolean;
	/** the new places of every tile, once a move or resize is released */
	onLayout: (layout: Layout) => void;
	label?: string;
}) {
	const ref = useRef<HTMLDivElement>(null);
	const [phone, setPhone] = useState(false);
	const [live, setLive] = useState<Layout | null>(null);
	const drag = useRef<Drag | null>(null);
	const [dragKey, setDragKey] = useState<string | null>(null);

	useEffect(() => {
		const mq = window.matchMedia('(max-width: 760px)');
		const on = () => setPhone(mq.matches);
		on();
		mq.addEventListener('change', on);
		return () => mq.removeEventListener('change', on);
	}, []);

	const shown = live ?? layout;
	const canEdit = editing && !phone;

	const cell = () => {
		const w = ref.current?.getBoundingClientRect().width ?? 1200;
		return { cw: (w + GAP_PX) / COLS, rh: ROW_PX + GAP_PX };
	};

	const start = (key: string, mode: Drag['mode']) => (e: PointerEvent<HTMLElement>) => {
		if (!canEdit || e.button !== 0) return;
		e.preventDefault();
		(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
		drag.current = {
			key,
			mode,
			start: layout[key],
			px: e.clientX,
			py: e.clientY,
			id: e.pointerId,
		};
		setDragKey(key);
	};
	const move = (e: PointerEvent<HTMLElement>) => {
		const d = drag.current;
		if (!d || d.id !== e.pointerId) return;
		const { cw, rh } = cell();
		const dx = Math.round((e.clientX - d.px) / cw);
		const dy = Math.round((e.clientY - d.py) / rh);
		const box =
			d.mode === 'move'
				? { ...d.start, x: d.start.x + dx, y: d.start.y + dy }
				: { ...d.start, w: d.start.w + dx, h: d.start.h + dy };
		setLive(resolve(layout, d.key, box));
	};
	const end = (e: PointerEvent<HTMLElement>) => {
		const d = drag.current;
		if (!d || d.id !== e.pointerId) return;
		drag.current = null;
		setDragKey(null);
		if (live && JSON.stringify(live) !== JSON.stringify(layout)) onLayout(live);
		setLive(null);
	};

	const keys = useCallback(
		(key: string) => (e: KeyboardEvent<HTMLElement>) => {
			const by: Record<string, [number, number]> = {
				ArrowLeft: [-1, 0],
				ArrowRight: [1, 0],
				ArrowUp: [0, -1],
				ArrowDown: [0, 1],
			};
			const step = by[e.key];
			if (!step || !canEdit) return;
			e.preventDefault();
			const b = layout[key];
			const box = e.shiftKey
				? { ...b, w: b.w + step[0], h: b.h + step[1] }
				: { ...b, x: b.x + step[0], y: b.y + step[1] };
			const next = resolve(layout, key, box);
			if (JSON.stringify(next) !== JSON.stringify(layout)) onLayout(next);
		},
		[canEdit, layout, onLayout],
	);

	// the page lists the tiles in reading order of their saved places (a drag in progress does not reorder them)
	const order = readingOrder(
		layout,
		items.map((i) => i.key),
	);
	const byKey = new Map(items.map((i) => [i.key, i]));
	const rows = Math.max(1, ...Object.values(shown).map((b) => b.y + b.h));

	return (
		<div
			ref={ref}
			className={`${styles.grid} ${canEdit ? styles.editing : ''}`}
			style={phone ? undefined : { gridTemplateRows: `repeat(${rows}, ${ROW_PX}px)` }}
			aria-label={label}
			data-grid-cols={phone ? 1 : COLS}
		>
			{order.map((k) => {
				const item = byKey.get(k);
				const b = shown[k];
				if (!item || !b) return null;
				const dragging = dragKey === k;
				const handle = canEdit ? (
					<button
						type="button"
						className={styles.handle}
						aria-label={`Move or resize ${item.title}`}
						title="Drag to move · arrows move, Shift + arrows resize"
						onPointerDown={start(k, 'move')}
						onPointerMove={move}
						onPointerUp={end}
						onPointerCancel={end}
						onKeyDown={keys(k)}
					>
						<svg viewBox="0 0 12 12" width="12" height="12" aria-hidden>
							{[2, 6, 10].flatMap((y) =>
								[4, 8].map((x) => (
									<circle
										key={`${x}${y}`}
										cx={x}
										cy={y}
										r="1.1"
										fill="currentColor"
									/>
								)),
							)}
						</svg>
					</button>
				) : null;
				return (
					<div
						key={k}
						className={`${styles.cell} ${dragging ? styles.dragging : ''}`}
						data-tile-key={k}
						data-layout={`${b.x},${b.y},${b.w},${b.h}`}
						style={
							phone
								? undefined
								: {
										gridColumn: `${b.x + 1} / span ${b.w}`,
										gridRow: `${b.y + 1} / span ${b.h}`,
									}
						}
					>
						{item.render(handle)}
						{canEdit && (
							<span
								className={styles.resize}
								role="presentation"
								title="Drag to resize"
								data-resize={k}
								onPointerDown={start(k, 'resize')}
								onPointerMove={move}
								onPointerUp={end}
								onPointerCancel={end}
							/>
						)}
					</div>
				);
			})}
		</div>
	);
}
