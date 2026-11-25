'use client';

/* "Synthesize ▾": turn a canvas page into a Word report, a PowerPoint or an Excel workbook. The report and the deck
   are written by the agent from the saved answers (grounded, to the reader's report skill), which takes 30–60 s the
   first time; the workbook needs no writing and comes at once. */

import { useEffect, useRef, useState } from 'react';
import { uiLang } from '@lib/i18n/lang';
import styles from './ExportMenu.module.css';
import { canvasBrowserService } from '@core/services/browser/canvas';


type Format = 'docx' | 'pptx' | 'xlsx';
const ITEMS: { format: Format; label: string; hint: string }[] = [
	{ format: 'docx', label: 'Report (.docx)', hint: 'A written report with charts and tables' },
	{ format: 'pptx', label: 'PowerPoint (.pptx)', hint: 'A deck: summary, one slide per theme' },
	{ format: 'xlsx', label: 'Excel (.xlsx)', hint: 'Every saved answer as a sheet of data' },
];

function nameFrom(header: string | null, fallback: string): string {
	const star = header?.match(/filename\*=UTF-8''([^;]+)/i);
	if (star) {
		try {
			return decodeURIComponent(star[1]);
		} catch {
			/* fall through */
		}
	}
	return header?.match(/filename="([^"]+)"/i)?.[1] ?? fallback;
}

export function ExportMenu({ pageId }: { pageId: number }) {
	const [open, setOpen] = useState(false);
	const [busy, setBusy] = useState<Format | null>(null);
	const [error, setError] = useState<string | null>(null);
	const box = useRef<HTMLDivElement>(null);

	useEffect(() => {
		if (!open) return;
		const close = (e: MouseEvent | KeyboardEvent) => {
			if (e instanceof KeyboardEvent ? e.key === 'Escape' : !box.current?.contains(e.target as Node)) setOpen(false);
		};
		document.addEventListener('mousedown', close);
		document.addEventListener('keydown', close);
		return () => {
			document.removeEventListener('mousedown', close);
			document.removeEventListener('keydown', close);
		};
	}, [open]);

	const run = async (format: Format) => {
		setOpen(false);
		setError(null);
		setBusy(format);
		try {
			const res = await canvasBrowserService.exportPage(pageId, format, uiLang());
			if (!res.ok) {
				const j = (await res.json().catch(() => ({}))) as { error?: string };
				throw new Error(j.error || `The file could not be made (${res.status}).`);
			}
			const blob = await res.blob();
			const href = URL.createObjectURL(blob);
			const a = document.createElement('a');
			a.href = href;
			a.download = nameFrom(res.headers.get('content-disposition'), `canvas.${format}`);
			document.body.appendChild(a);
			a.click();
			a.remove();
			setTimeout(() => URL.revokeObjectURL(href), 30_000);
		} catch (e) {
			setError(e instanceof Error ? e.message : 'The file could not be made.');
		} finally {
			setBusy(null);
		}
	};

	return (
		<div className={styles.wrap} ref={box}>
			<button
				type="button"
				className={styles.trigger}
				aria-haspopup="menu"
				aria-expanded={open}
				disabled={!!busy}
				onClick={() => setOpen((o) => !o)}
			>
				{busy ? (
					<>
						<span className={styles.spin} aria-hidden /> {busy === 'xlsx' ? 'Building the workbook…' : 'Writing the synthesis…'}
					</>
				) : (
					<>
						<span aria-hidden>✦</span> Synthesize <span aria-hidden className={styles.caret}>▾</span>
					</>
				)}
			</button>
			{open && (
				<div className={styles.menu} role="menu" aria-label="Synthesize this page">
					{ITEMS.map((it) => (
						<button key={it.format} type="button" role="menuitem" className={styles.item} onClick={() => run(it.format)}>
							<b>{it.label}</b>
							<small>{it.hint}</small>
						</button>
					))}
				</div>
			)}
			{busy && busy !== 'xlsx' && <p className={styles.note}>This can take 30–60 seconds the first time.</p>}
			{error && (
				<p className={styles.error} role="alert">
					{error}{' '}
					<button type="button" className={styles.retry} onClick={() => setError(null)}>
						Close
					</button>
				</p>
			)}
		</div>
	);
}
