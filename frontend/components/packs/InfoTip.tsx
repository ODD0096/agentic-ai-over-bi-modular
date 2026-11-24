'use client';

/* A tile's subtitle behind an ⓘ next to its title (owner, 19 Nov 2026: "not directly on the tile, to save time"). The
   text opens on hover or keyboard focus, drawn on the page body so a card's clipped edge never cuts it off. */

import { useId, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import styles from './packs.module.css';

export function InfoTip({ text }: { text: string }) {
	const ref = useRef<HTMLButtonElement>(null);
	const id = useId();
	const [at, setAt] = useState<{ x: number; y: number; below: boolean } | null>(null);
	const show = () => {
		const r = ref.current?.getBoundingClientRect();
		if (!r) return;
		// above the icon, or below it near the top of the screen; kept inside the screen's width
		const below = r.top < 120;
		const x = Math.min(Math.max(r.left + r.width / 2, 170), window.innerWidth - 170);
		setAt({ x, y: below ? r.bottom + 8 : r.top - 8, below });
	};
	const hide = () => setAt(null);
	return (
		<>
			<button
				ref={ref}
				type="button"
				className={styles.infoTip}
				aria-label="About this tile"
				aria-describedby={at ? id : undefined}
				onMouseEnter={show}
				onMouseLeave={hide}
				onFocus={show}
				onBlur={hide}
				onKeyDown={(e) => e.key === 'Escape' && hide()}
			>
				<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
					<circle
						cx="8"
						cy="8"
						r="6.6"
						fill="none"
						stroke="currentColor"
						strokeWidth="1.3"
					/>
					<circle cx="8" cy="4.9" r="0.95" fill="currentColor" />
					<path
						d="M8 7.2v4.4"
						stroke="currentColor"
						strokeWidth="1.4"
						strokeLinecap="round"
					/>
				</svg>
			</button>
			{at &&
				createPortal(
					<span
						id={id}
						role="tooltip"
						className={`${styles.infoTipText} ${at.below ? styles.infoTipBelow : ''}`}
						style={{ left: at.x, top: at.y }}
					>
						{text}
					</span>,
					document.body,
				)}
		</>
	);
}
