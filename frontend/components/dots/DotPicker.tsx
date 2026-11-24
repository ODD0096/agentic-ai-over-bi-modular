'use client';

/* "Customize your dot": rows of colours, characters and pets, each scrolling on its own with
   ‹ › buttons, an "add your own" picture first among the characters, and a preview with the name.
   One choice across all rows (a radio group); keyboard: Tab to a tile, arrow keys along a row. */

import { useCallback, useEffect, useId, useState, type ChangeEvent, type KeyboardEvent, type ReactNode } from 'react';
import { DOT_CHARACTERS, DOT_COLORS, DOT_PETS, DotAvatar, dotName, sameLook, type DotLook } from './DotArt';
import styles from './dots.module.css';

const MAX_BYTES = 1024 * 1024;
const SIDE = 256;

/** Read a picture and crop it to a 256 px square, as a data URL. */
async function toSquare(file: File): Promise<string> {
	const url = await new Promise<string>((resolve, reject) => {
		const r = new FileReader();
		r.onload = () => resolve(String(r.result));
		r.onerror = () => reject(r.error);
		r.readAsDataURL(file);
	});
	const img = await new Promise<HTMLImageElement>((resolve, reject) => {
		const i = new Image();
		i.onload = () => resolve(i);
		i.onerror = () => reject(new Error('unreadable'));
		i.src = url;
	});
	const canvas = document.createElement('canvas');
	canvas.width = SIDE;
	canvas.height = SIDE;
	const ctx = canvas.getContext('2d');
	if (!ctx) return url;
	const s = Math.min(img.naturalWidth, img.naturalHeight);
	ctx.drawImage(img, (img.naturalWidth - s) / 2, (img.naturalHeight - s) / 2, s, s, 0, 0, SIDE, SIDE);
	const webp = canvas.toDataURL('image/webp', 0.9);
	return webp.startsWith('data:image/webp') ? webp : canvas.toDataURL('image/png');
}

function Chevron({ dir }: { dir: 'prev' | 'next' }) {
	return (
		<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden>
			<path d={dir === 'prev' ? 'M10 3L5 8l5 5' : 'M6 3l5 5-5 5'} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
		</svg>
	);
}

function Row({ title, children }: { title: string; children: ReactNode }) {
	const id = useId();
	const [track, setTrack] = useState<HTMLDivElement | null>(null);
	const [edge, setEdge] = useState({ start: true, end: true });

	const measure = useCallback(() => {
		if (!track) return;
		const max = track.scrollWidth - track.clientWidth;
		const pos = Math.abs(track.scrollLeft); // negative in right-to-left pages
		setEdge({ start: pos <= 2, end: pos >= max - 2 });
	}, [track]);

	useEffect(() => {
		if (!track) return;
		const ro = new ResizeObserver(measure);
		ro.observe(track);
		return () => ro.disconnect();
	}, [track, measure]);

	const go = (step: 1 | -1) => {
		if (!track) return;
		const rtl = getComputedStyle(track).direction === 'rtl';
		track.scrollBy({ left: step * (rtl ? -1 : 1) * track.clientWidth * 0.8, behavior: 'smooth' });
	};

	const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
		if (!track) return;
		const tiles = [...track.querySelectorAll<HTMLElement>('[data-tile]')];
		const at = tiles.indexOf(document.activeElement as HTMLElement);
		if (at < 0) return;
		const rtl = getComputedStyle(track).direction === 'rtl';
		let next = at;
		if (e.key === 'ArrowRight') next = at + (rtl ? -1 : 1);
		else if (e.key === 'ArrowLeft') next = at + (rtl ? 1 : -1);
		else if (e.key === 'Home') next = 0;
		else if (e.key === 'End') next = tiles.length - 1;
		else return;
		e.preventDefault();
		const t = tiles[Math.max(0, Math.min(tiles.length - 1, next))];
		t.focus();
		t.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' });
	};

	return (
		<section className={styles.row} role="group" aria-labelledby={id}>
			<div className={styles.rowHead}>
				<h3 id={id} className={styles.rowTitle}>
					{title}
				</h3>
				<div className={styles.arrows}>
					<button type="button" className={styles.arrow} onClick={() => go(-1)} disabled={edge.start} aria-label={`Previous ${title.toLowerCase()}`}>
						<Chevron dir="prev" />
					</button>
					<button type="button" className={styles.arrow} onClick={() => go(1)} disabled={edge.end} aria-label={`More ${title.toLowerCase()}`}>
						<Chevron dir="next" />
					</button>
				</div>
			</div>
			<div className={styles.track} ref={setTrack} onScroll={measure} onKeyDown={onKeyDown}>
				{children}
			</div>
		</section>
	);
}

function Tile({ selected, label, onSelect, children }: { selected: boolean; label: string; onSelect: () => void; children: ReactNode }) {
	return (
		<button
			type="button"
			role="radio"
			aria-checked={selected}
			aria-label={label}
			data-tile
			className={`${styles.tile} ${selected ? styles.on : ''}`}
			onClick={onSelect}
		>
			{children}
		</button>
	);
}

function SmileyPlus() {
	return (
		<svg viewBox="0 0 32 32" width="30" height="30" aria-hidden>
			<path d="M24.5 13.5A10.5 10.5 0 1 1 18 5.8" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
			<circle cx="11.2" cy="14" r="1.5" fill="currentColor" />
			<circle cx="18.2" cy="14" r="1.5" fill="currentColor" />
			<path d="M10.5 19.2Q14.7 23.4 19 19.2" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
			<path d="M25 3.5v7M21.5 7h7" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
		</svg>
	);
}

export function DotPicker({ value, onChange, name }: { value: DotLook; onChange: (l: DotLook) => void; name: string }) {
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [upload, setUpload] = useState<string | null>(value.kind === 'upload' && value.src ? value.src : null);

	const onFile = async (e: ChangeEvent<HTMLInputElement>) => {
		const file = e.target.files?.[0];
		e.target.value = '';
		if (!file) return;
		if (!file.type.startsWith('image/')) return setError('Choose an image file.');
		if (file.size > MAX_BYTES) return setError('The picture is larger than 1 MB.');
		setBusy(true);
		try {
			const src = await toSquare(file);
			setUpload(src);
			setError(null);
			onChange({ kind: 'upload', src });
		} catch {
			setError('This picture could not be read.');
		} finally {
			setBusy(false);
		}
	};

	const tile = (look: DotLook, label: string, size = 60) => (
		<Tile key={`${look.kind}:${look.id ?? look.src?.slice(-24)}`} selected={sameLook(value, look)} label={label} onSelect={() => onChange(look)}>
			<DotAvatar look={look} size={size} title={label} />
		</Tile>
	);

	return (
		<div className={styles.picker}>
			<div className={styles.grid}>
				<div className={styles.rows} role="radiogroup" aria-label="Choose your dot">
					<Row title="Colors">{DOT_COLORS.map((c) => tile({ kind: 'color', id: c.id }, c.name, 56))}</Row>
					<Row title="Characters">
						<label className={`${styles.tile} ${styles.add}`} aria-busy={busy}>
							<input type="file" accept="image/*" className={styles.file} onChange={onFile} aria-label="Add your own picture" />
							<SmileyPlus />
						</label>
						{upload ? tile({ kind: 'upload', src: upload }, 'Your picture') : null}
						{DOT_CHARACTERS.map((c) => tile({ kind: 'character', id: c.id }, c.name))}
					</Row>
					<Row title="Pets">{DOT_PETS.map((p) => tile({ kind: 'pet', id: p.id }, p.name))}</Row>
					{error ? (
						<p role="alert" className={styles.error}>
							{error}
						</p>
					) : null}
				</div>
				<div className={styles.preview} aria-live="polite">
					<DotAvatar look={value} size={160} title={`${name}: ${dotName(value)}`} />
					<p className={styles.name}>{name}</p>
					<p className={styles.look}>{dotName(value)}</p>
				</div>
			</div>
		</div>
	);
}
