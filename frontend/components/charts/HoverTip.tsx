'use client';

/* A hover label that follows the pointer over a chart: the dynamic label for every visual in
   ECL Narrator. The chart box gets `attach` as its ref; each mark spreads `bind(content)`.
   Content is a title and rows of label + value, optionally with a colour.

   The label is drawn in the page layer (a portal, position: fixed) at the pointer itself, so no tile
   clips it; it is moved on every animation frame without a React render, kept inside the window, and
   its pointer always points at the mouse — also when the label is pushed back from an edge. */

import {
	useCallback,
	useEffect,
	useLayoutEffect,
	useRef,
	useState,
	type MouseEvent,
	type ReactNode,
} from 'react';
import { createPortal } from 'react-dom';

export type TipRow = { label: string; value: string; color?: string; strong?: boolean };
export type TipContent = { title: string; rows: TipRow[]; note?: string };

const GAP = 14; // between the pointer and the label
const EDGE = 8; // keep this far from the window edge

export function useHoverTip<T extends HTMLElement = HTMLDivElement>() {
	// a callback ref (element in state), kept for the charts that pass it as their box ref
	const [, attach] = useState<T | null>(null);
	const [content, setContent] = useState<TipContent | null>(null);
	const box = useRef<HTMLDivElement | null>(null);
	const at = useRef({ x: 0, y: 0 });
	const frame = useRef(0);

	const place = useCallback(() => {
		frame.current = 0;
		const el = box.current;
		if (!el) return;
		const { x, y } = at.current;
		const w = el.offsetWidth;
		const h = el.offsetHeight;
		const left = Math.min(Math.max(x - w / 2, EDGE), window.innerWidth - w - EDGE);
		const below = y - h - GAP < EDGE; // no room above the pointer: show the label under it
		const top = below ? y + GAP + 4 : y - h - GAP;
		el.style.transform = `translate3d(${Math.round(left)}px, ${Math.round(top)}px, 0)`;
		el.style.setProperty(
			'--ff-tip-arrow',
			`${Math.round(Math.min(Math.max(x - left, 12), w - 12))}px`,
		);
		el.dataset.below = below ? '1' : '0';
		el.style.visibility = 'visible';
	}, []);

	const schedule = useCallback(() => {
		if (!frame.current) frame.current = requestAnimationFrame(place);
	}, [place]);

	const show = useCallback(
		(e: MouseEvent, next: TipContent) => {
			at.current = { x: e.clientX, y: e.clientY };
			// a new mark: new content (one render); the same mark: only move the label
			setContent((cur) =>
				cur &&
				cur.title === next.title &&
				cur.rows.length === next.rows.length &&
				cur.rows[0]?.value === next.rows[0]?.value
					? cur
					: next,
			);
			schedule();
		},
		[schedule],
	);
	const hide = useCallback(() => setContent(null), []);
	const bind = useCallback(
		(c: TipContent) => ({
			onMouseMove: (e: MouseEvent) => show(e, c),
			onMouseEnter: (e: MouseEvent) => show(e, c),
			onMouseLeave: hide,
		}),
		[show, hide],
	);

	// place a new label before it is painted, so it never shows at a stale spot
	useLayoutEffect(() => {
		if (content) place();
	}, [content, place]);
	useEffect(() => () => cancelAnimationFrame(frame.current), []);
	// a label must not stay behind when the page scrolls under a still pointer
	useEffect(() => {
		if (!content) return;
		const off = () => setContent(null);
		window.addEventListener('scroll', off, { capture: true, passive: true });
		return () => window.removeEventListener('scroll', off, { capture: true });
	}, [content]);

	const node: ReactNode =
		content && typeof document !== 'undefined'
			? createPortal(
					<div
						ref={box}
						role="tooltip"
						className="ff-tip"
						style={{ visibility: 'hidden' }}
					>
						<b className="ff-tip-title">{content.title}</b>
						{content.rows.map((r, i) => (
							<span
								key={i}
								className={`ff-tip-row ${r.strong ? 'ff-tip-strong' : ''}`}
							>
								{r.color && <i style={{ background: r.color }} />}
								<span>{r.label}</span>
								<em>{r.value}</em>
							</span>
						))}
						{content.note && <small className="ff-tip-note">{content.note}</small>}
					</div>,
					document.body,
				)
			: null;

	return { attach, bind, show, hide, node, active: content };
}
