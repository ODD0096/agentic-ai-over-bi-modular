'use client';

/* The evidence behind one figure (owner, 19 Nov 2026: "from the dashboard I want to see the references and pop up the
   exact lines, including the calculations"). A tile row may carry `evidence`: a title, the formula, which direction is
   favourable, and the sides of the comparison, each with its value and the parts it is calculated from. A part read
   from a document carries the document, the page and the line exactly as printed; the pop-up opens that document at
   that page. A part without a document comes from the general ledger. */

import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { documentsBrowserService } from '@core/services/browser/documents';

export type EvidencePart = {
	label: string;
	value: number | null;
	document?: string | null;
	page?: string | null;
	line?: string | null;
};
export type EvidenceSide = { who: string; value: number | null; parts: EvidencePart[] | null };
export type Evidence = { title: string; formula: string; better?: string; sides: EvidenceSide[] };

const money = (v: number | null) =>
	v === null || v === undefined
		? '—'
		: v.toLocaleString('en-US', { maximumFractionDigits: 1, minimumFractionDigits: 1 });
const share = (v: number | null) =>
	v === null || v === undefined ? '—' : `${(v * 100).toFixed(1)}%`;
const pageNumber = (page?: string | null) => Number(String(page ?? '').replace(/\D+/g, '')) || 1;

export function EvidencePopup({ evidence, onClose }: { evidence: Evidence; onClose: () => void }) {
	const [open, setOpen] = useState<{ document: string; page: number; line: string } | null>(null);
	useEffect(() => {
		const key = (e: KeyboardEvent) => e.key === 'Escape' && (open ? setOpen(null) : onClose());
		window.addEventListener('keydown', key);
		return () => window.removeEventListener('keydown', key);
	}, [open, onClose]);
	const [a, b] = evidence.sides;
	const diff =
		a?.value !== null && b?.value !== null && a && b ? (a.value ?? 0) - (b.value ?? 0) : null;
	const good = diff !== null && (evidence.better === 'lower' ? diff <= 0 : diff >= 0);
	return createPortal(
		<div
			className="fixed inset-0 z-[90] flex items-center justify-center bg-[rgba(20,20,30,0.22)] p-5 backdrop-blur-sm"
			onClick={onClose}
		>
			<div
				role="dialog"
				aria-modal="true"
				aria-label={evidence.title}
				onClick={(e) => e.stopPropagation()}
				className="flex max-h-[calc(var(--ff-dvh,100dvh)-40px)] w-[min(980px,100%)] flex-col gap-4 overflow-y-auto rounded-[28px] border border-white/70 bg-white/85 p-7 text-[var(--ff-title)] shadow-[0_40px_80px_-30px_rgba(20,20,40,0.45)] backdrop-blur-xl"
			>
				<header className="flex items-start justify-between gap-4">
					<div>
						<p className="text-[12px] text-[var(--ff-fg-muted)]">Evidence</p>
						<h2 className="text-[20px] font-semibold tracking-[-0.01em]">
							{evidence.title}
						</h2>
						<p className="mt-1 text-[13px] text-[var(--ff-fg-muted)]">
							{evidence.formula} ·{' '}
							{evidence.better === 'lower' ? 'lower is better' : 'higher is better'}
						</p>
					</div>
					<button
						type="button"
						onClick={onClose}
						aria-label="Close"
						className="flex h-9 w-9 items-center justify-center rounded-full border border-[var(--ff-border-subtle)] bg-white/70 text-[18px] hover:bg-white"
					>
						×
					</button>
				</header>
				{diff !== null ? (
					<p className="text-[14px]">
						{a.who} {share(a.value)} against {b.who} {share(b.value)}:{' '}
						<span
							className={`font-semibold ${good ? 'text-[#157347]' : 'text-[#b42318]'}`}
						>
							{diff >= 0 ? '+' : '−'}
							{(Math.abs(diff) * 100).toFixed(1)} percentage points
						</span>
					</p>
				) : null}
				<div className="grid gap-4 md:grid-cols-2">
					{evidence.sides.map((side) => (
						<section
							key={side.who}
							className="rounded-[20px] border border-[var(--ff-border-subtle)] bg-white/70 p-4"
						>
							<h3 className="flex items-baseline justify-between text-[14px] font-semibold">
								<span>{side.who}</span>
								<span className="tabular-nums">{share(side.value)}</span>
							</h3>
							<ul className="mt-3 flex flex-col gap-2.5">
								{(side.parts ?? []).map((p, i) => (
									<li key={`${p.label}-${i}`} className="text-[13px]">
										<div className="flex items-baseline justify-between gap-3">
											<span>{p.label}</span>
											{p.value !== null && p.value !== undefined ? (
												<span className="font-medium tabular-nums">
													{money(p.value)}
												</span>
											) : null}
										</div>
										{p.document ? (
											<div className="mt-1 flex items-center justify-between gap-2 rounded-[10px] bg-[rgba(28,28,31,0.05)] px-2.5 py-1.5">
												<code
													className="truncate font-mono text-[11.5px]"
													title={p.line ?? ''}
												>
													{p.line}
												</code>
												<button
													type="button"
													onClick={() =>
														setOpen({
															document: p.document!,
															page: pageNumber(p.page),
															line: p.line ?? '',
														})
													}
													className="shrink-0 rounded-full bg-[var(--ff-solid,#1c1c1f)] px-2.5 py-[3px] text-[11px] font-medium text-white"
													title={`${p.document}, ${p.page}`}
												>
													Open {p.page}
												</button>
											</div>
										) : (
											<p className="mt-0.5 text-[11.5px] text-[var(--ff-fg-muted)]">
												{side.who.startsWith('Corvane')
													? 'General ledger, the quarter’s posted lines'
													: ''}
											</p>
										)}
									</li>
								))}
							</ul>
						</section>
					))}
				</div>
				{open ? (
					<section className="flex flex-col gap-2">
						<div className="flex items-center justify-between text-[12px] text-[var(--ff-fg-muted)]">
							<span>
								{open.document} · page {open.page}
							</span>
							<span className="flex gap-3">
								<a
									href={`/api/datasources/documents/${encodeURIComponent(open.document)}/file`}
									download
									className="underline"
								>
									Download the PDF
								</a>
								<button
									type="button"
									onClick={() => setOpen(null)}
									className="underline"
								>
									Close the document
								</button>
							</span>
						</div>
						<DocumentPage document={open.document} page={open.page} cited={open.line} />
					</section>
				) : null}
			</div>
		</div>,
		document.body,
	);
}

/** A tile row's `evidence` (a JSON object from the tile's SQL), or null when the row has none. */
export const asEvidence = (v: unknown): Evidence | null =>
	v && typeof v === 'object' && 'sides' in v ? (v as Evidence) : null;

const same = (a: string, b: string) =>
	a.replace(/\s+/g, ' ').trim() === b.replace(/\s+/g, ' ').trim();

/** One page of a document as the parser reads it from the kept file: each line laid out like the statement (the label
 *  on the left, the figures on the right), the cited line marked, so the figure can be found in place. */
function DocumentPage({
	document: id,
	page,
	cited,
}: {
	document: string;
	page: number;
	cited: string;
}) {
	const [data, setData] = useState<{ lines: string[]; pages: number } | { error: string } | null>(
		null,
	);
	useEffect(() => {
		let live = true;
		documentsBrowserService
			.getPage(id, page)
			.then((r) =>
				r.ok
					? r.json()
					: Promise.reject(new Error(`The page could not be read (${r.status}).`)),
			)
			.then((j) => live && setData({ lines: j.lines, pages: j.pages }))
			.catch((e: Error) => live && setData({ error: e.message }));
		return () => {
			live = false;
		};
	}, [id, page]);
	if (!data) return <p className="text-[13px] text-[var(--ff-fg-muted)]">Reading the page…</p>;
	if ('error' in data) return <p className="text-[13px] text-[#b42318]">{data.error}</p>;
	return (
		<div className="rounded-[16px] border border-[var(--ff-border-subtle)] bg-white px-8 py-6 shadow-[0_8px_24px_-16px_rgba(20,20,40,0.35)]">
			{data.lines.map((line, i) => {
				const cells = line.split(/\s{2,}/);
				const hit = cited && same(line, cited);
				return (
					<div
						key={i}
						ref={hit ? (el) => el?.scrollIntoView({ block: 'center' }) : undefined}
						className={`flex items-baseline gap-4 rounded-[6px] px-2 py-[3px] text-[12.5px] ${
							i === 0 ? 'text-[16px] font-semibold' : ''
						} ${hit ? 'bg-[var(--ff-accent,#F2DC3B)] font-semibold shadow-[0_0_0_2px_rgba(28,28,31,0.35)]' : ''}`}
					>
						<span className="min-w-0 flex-1">{cells[0]}</span>
						{cells.slice(1).map((c, k) => (
							<span key={k} className="w-[88px] text-right tabular-nums">
								{c}
							</span>
						))}
					</div>
				);
			})}
			<p className="mt-3 text-right text-[11px] text-[var(--ff-fg-muted)]">
				Page {page} of {data.pages}
			</p>
		</div>
	);
}
