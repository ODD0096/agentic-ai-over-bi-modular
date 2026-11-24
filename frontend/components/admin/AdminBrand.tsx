'use client';

/* Admin → Brand: the organisation's colours. Every screen uses the Frontier yellow palette (one yellow accent with ink
   text, ink for the data; owner decision of 12 Nov 2026), shown first and marked "In use" (audit AD3). The stored
   palettes ("linear", "classic", or the organisation's own design system made from screenshots) are kept under their
   stored ids — app/layout.tsx reads them for data-palette and the default theme — and listed below as other palettes. */

import { PageHeader } from '@/components/work/ui';
import { useEffect, useState, type CSSProperties } from 'react';
import { useReasonDialog } from '@/components/predict/ReasonDialog';
import styles from './admin.module.css';
import { plainError } from '@/lib/failText';

type Tokens = Record<string, string>;
type View = {
	current: string;
	custom: Tokens | null;
	custom_name: string | null;
	palettes: Record<string, { name: string; tokens: Tokens }>;
};
type Proposal = {
	name: string;
	why: string;
	colours: { hex: string; share: number; lightness: number; saturation: number }[];
	tokens: Tokens;
};

const vars = (t: Tokens): CSSProperties =>
	({
		'--p-accent': t.accent,
		'--p-deep': t.accent_deep,
		'--p-pale': t.accent_pale,
		'--p-lime': t.lime,
		'--p-text': t.accent_text_dark,
	}) as CSSProperties;

/** What the palette looks like in use: a button, a badge, a selected item and a small bar chart. */
function Preview({ tokens }: { tokens: Tokens }) {
	return (
		<div className={styles.preview} style={vars(tokens)} aria-label="Preview">
			<div className={styles.row}>
				<span className={styles.pvButton}>Export</span>
				<span className={styles.pvGhost}>Cancel</span>
				<span className={styles.pvBadge}>Target met</span>
				<span className={styles.pvLink}>Ask about this →</span>
			</div>
			<div className={styles.pvBars} aria-hidden>
				{[72, 54, 88, 40, 63].map((h, i) => (
					<span
						key={i}
						style={{
							height: `${h}%`,
							background: i === 2 ? 'var(--p-lime)' : 'var(--p-accent)',
						}}
					/>
				))}
			</div>
			<div className={styles.row}>
				{['accent', 'accent_deep', 'accent_pale', 'lime'].map((k) => (
					<span key={k} className={styles.swatch}>
						<i style={{ background: tokens[k] }} />
						{k.replace('_', ' ')} {tokens[k]}
					</span>
				))}
			</div>
		</div>
	);
}

/** The palette every screen uses now: the owner's yellow accent, ink on it, the calm second hue of the series. */
const IN_USE: Tokens = {
	accent: '#f2dc3b',
	accent_deep: '#d9c225',
	accent_pale: '#f8efb0',
	lime: '#8fb08a',
	accent_text_dark: '#1c1c1f',
};

/** Readable names for the stored palettes (the stored ids stay as they are). */
const OTHER_NAME: Record<string, string> = {
	linear: 'Indigo (earlier default)',
	classic: 'Violet and lime (the original look)',
};

export function AdminBrand() {
	const [v, setV] = useState<View | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [proposal, setProposal] = useState<Proposal | null>(null);
	const { askReason, reasonDialog } = useReasonDialog();
	useEffect(() => {
		fetch('/api/packs/admin/brand', { cache: 'no-store' })
			.then(async (r) =>
				r.ok
					? r.json()
					: Promise.reject(
							new Error((await r.json().catch(() => ({}))).detail ?? 'Not available'),
						),
			)
			.then(setV)
			.catch((e: Error) => setError(plainError(e)));
	}, []);

	const apply = async (palette: string, name?: string, tokens?: Tokens) => {
		setError(null);
		try {
			const reason = await askReason(
				`Use ${name ?? OTHER_NAME[palette] ?? v?.palettes[palette]?.name ?? palette} for the organisation`,
				{
					confirm: 'Apply',
				},
			);
			const r = await fetch('/api/packs/admin/brand', {
				method: 'PUT',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ palette, name, tokens, reason }),
			});
			if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? 'Not applied');
			setV(await r.json());
			// the whole app takes the new colours
			window.location.reload();
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setError((e as Error).message);
		}
	};

	const extract = async (files: FileList | null) => {
		if (!files || files.length === 0) return;
		setBusy(true);
		setError(null);
		setProposal(null);
		const form = new FormData();
		Array.from(files)
			.slice(0, 6)
			.forEach((f) => form.append('files', f));
		try {
			const r = await fetch('/api/packs/admin/brand/extract', { method: 'POST', body: form });
			if (!r.ok)
				throw new Error(
					(await r.json().catch(() => ({}))).detail ??
						'The screenshots could not be read',
				);
			setProposal(await r.json());
		} catch (e) {
			setError((e as Error).message);
		} finally {
			setBusy(false);
		}
	};

	return (
		<div className={styles.page}>
			<PageHeader
				title="Brand"
				sub="The organisation's colours. Choose a palette or make one from your own material; people still pick dark or light themselves."
			/>
			{error && <p className={styles.error}>{error}</p>}
			{!v && !error && <div className={styles.skeleton} />}
			{v && (
				<>
					<section className={styles.panel} aria-label="Frontier yellow">
						<div className={styles.row} style={{ justifyContent: 'space-between' }}>
							<h2>
								Frontier yellow
								<span className={styles.tag} style={{ marginLeft: 8 }}>
									{v.current === 'custom' && v.custom
										? 'Replaced by your own brand'
										: 'In use'}
								</span>
							</h2>
						</div>
						<p className={styles.muted}>
							One yellow accent with ink text, ink for the data.{' '}
							{v.current === 'custom' && v.custom
								? 'Your own brand below sets the accent instead.'
								: 'Every screen uses it, Admin included.'}
						</p>
						<Preview tokens={IN_USE} />
					</section>
					{/* the earlier palettes are outside the design system: kept and still choosable, folded away (owner, 22 Nov
					    2026: the whole app uses the design system) */}
					<details>
						<summary
							style={{
								margin: '6px 0 0',
								fontSize: 13,
								fontWeight: 600,
								cursor: 'pointer',
							}}
						>
							Earlier palettes, outside the design system
						</summary>
						{Object.entries(v.palettes).map(([id, p]) => (
							<section
								key={id}
								className={styles.panel}
								aria-label={OTHER_NAME[id] ?? p.name}
							>
								<div
									className={styles.row}
									style={{ justifyContent: 'space-between' }}
								>
									<h2>
										{OTHER_NAME[id] ?? p.name}
										{v.current === id && (
											<span
												className={styles.muted}
												style={{ marginLeft: 8, fontWeight: 400 }}
											>
												· saved earlier: only its default theme (light or
												dark) applies; its colours are not used
											</span>
										)}
									</h2>
									<button
										type="button"
										className={styles.primaryBtn}
										disabled={v.current === id}
										onClick={() => apply(id)}
									>
										{v.current === id
											? 'Saved earlier'
											: 'Use for the default theme'}
									</button>
								</div>
								<Preview tokens={p.tokens} />
							</section>
						))}
					</details>
					{v.custom && (
						<section className={styles.panel} aria-label="Own brand">
							<div className={styles.row} style={{ justifyContent: 'space-between' }}>
								<h2>
									{v.custom_name ?? 'Own brand'}
									{v.current === 'custom' && (
										<span
											className={styles.muted}
											style={{ marginLeft: 8, fontWeight: 400 }}
										>
											· saved earlier: its colours are not used; every screen
											uses Frontier yellow
										</span>
									)}
								</h2>
							</div>
							<Preview tokens={v.custom} />
						</section>
					)}
					<section
						className={styles.panel}
						aria-label="Make a design system from screenshots"
					>
						<h2>Make a design system from screenshots</h2>
						<p className={styles.muted}>
							Add up to six screenshots of your website, app or slides. The colours
							are measured in the images; an agent decides which is the action colour
							and which the positive one. Nothing changes until you apply it.
						</p>
						<label className={styles.pill} style={{ alignSelf: 'flex-start' }}>
							{busy ? 'Reading the screenshots…' : 'Choose screenshots'}
							<input
								type="file"
								accept="image/png,image/jpeg,image/webp"
								multiple
								hidden
								disabled={busy}
								onChange={(e) => void extract(e.target.files)}
							/>
						</label>
						{proposal && (
							<>
								<h2>{proposal.name}</h2>
								<p className={styles.muted}>{proposal.why}</p>
								<div className={styles.row}>
									{proposal.colours.slice(0, 10).map((c) => (
										<span
											key={c.hex}
											className={styles.swatch}
											title={`${(c.share * 100).toFixed(1)}% of the pixels`}
										>
											<i style={{ background: c.hex }} />
											{c.hex}
										</span>
									))}
								</div>
								<Preview tokens={proposal.tokens} />
								<div className={styles.row} style={{ justifyContent: 'flex-end' }}>
									<button
										type="button"
										className={styles.pill}
										onClick={() => setProposal(null)}
									>
										Discard
									</button>
									<button
										type="button"
										className={styles.primaryBtn}
										onClick={() =>
											apply('custom', proposal.name, proposal.tokens)
										}
									>
										Apply to the organisation
									</button>
								</div>
							</>
						)}
					</section>
				</>
			)}
			{reasonDialog}
		</div>
	);
}
