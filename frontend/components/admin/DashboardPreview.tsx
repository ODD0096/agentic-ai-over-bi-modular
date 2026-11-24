'use client';

/* Admin → Modules → a dashboard pill (owner, 20 Nov 2026): a centered glass pop-up previewing the dashboard as people
   see it — its title, period, KPI row and its tiles with their charts — read from the dashboard engine
   (/api/packs/dashboards/{id}), never written for the preview. Its on/off is switched from here too. The pop-up is a
   portalled role="dialog", so it grows out of the pill that opened it (PopupMotion). */

import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import E from '@/components/eclRiskPage/eclRisk.module.css';
import {
	getJson,
	Kpis,
	TileBody,
	type Glossary,
	type Target,
	type Tile,
} from '@/components/packs/tiles';
import styles from './admin.module.css';

type Dash = {
	title: string;
	subtitle?: string | null;
	period_label?: string;
	tiles: Tile[];
	glossary?: Glossary[];
	targets?: Target[];
};

/* tiles that read their own API or edit something: named, opened on the dashboard itself */
const INTERACTIVE = new Set([
	'scenario',
	'scenario_planner',
	'scenario_bridge',
	'metric_explorer',
	'variance_investigation',
	'commentary',
]);

export function DashboardPreview({
	id,
	title,
	on,
	onToggle,
	onClose,
}: {
	id: string;
	title: string;
	on: boolean;
	onToggle: () => void;
	onClose: () => void;
}) {
	const [dash, setDash] = useState<Dash | null>(null);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => {
		let live = true;
		getJson<Dash>(`/api/packs/dashboards/${encodeURIComponent(id)}`)
			.then((d) => live && setDash(d))
			.catch(
				() =>
					live &&
					setError(
						'This dashboard cannot be read for a preview right now (it may be switched off for the organisation, which hides it from everyone).',
					),
			);
		const key = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
		window.addEventListener('keydown', key);
		return () => {
			live = false;
			window.removeEventListener('keydown', key);
		};
	}, [id, onClose]);
	const kpis = dash?.tiles.find((t) => t.type === 'kpis');
	const rest = (dash?.tiles ?? []).filter((t) => t.type !== 'kpis');
	return createPortal(
		<div className={`${E.portalRoot} ${E.glassLook}`}>
			<div
				className={E.overlay}
				role="dialog"
				aria-modal="true"
				aria-label={`Preview of ${title}`}
				onClick={onClose}
			>
				<div className={E.modal} onClick={(e) => e.stopPropagation()}>
					<button type="button" className={E.close} onClick={onClose} aria-label="Close">
						×
					</button>
					<p className={E.modalEyebrow}>
						Preview{dash?.period_label ? ` · ${dash.period_label}` : ''}
					</p>
					<h2 className={E.modalTitle}>{dash?.title ?? title}</h2>
					{dash?.subtitle ? <p className={styles.muted}>{dash.subtitle}</p> : null}
					<div className={styles.row}>
						<button
							type="button"
							className={on ? styles.pillOn : styles.pill}
							aria-pressed={on}
							onClick={onToggle}
						>
							{on ? 'On by default' : 'Off by default'}
						</button>
						<a className={styles.pill} href={`/dashboards/${encodeURIComponent(id)}`}>
							Open the dashboard
						</a>
						<span className={styles.muted}>
							Changes take effect when you save the module&apos;s defaults.
						</span>
					</div>
					{error ? <p className={styles.muted}>{error}</p> : null}
					{!dash && !error ? <div className={styles.skeleton} /> : null}
					{kpis ? (
						<div className={E.modalChart}>
							<Kpis
								tile={kpis}
								targets={dash?.targets ?? []}
								glossary={dash?.glossary ?? []}
							/>
						</div>
					) : null}
					{rest.length ? (
						<div className={styles.previewGrid}>
							{rest.map((t) => (
								<section
									key={t.id}
									className={E.modalChart}
									aria-label={t.title ?? t.id}
								>
									<h3 className={E.modalH}>{t.title ?? t.id}</h3>
									{INTERACTIVE.has(t.type) ? (
										<p className={styles.muted}>
											An interactive tile: open the dashboard to use it.
										</p>
									) : (
										<TileBody
											tile={t}
											targets={dash?.targets ?? []}
											glossary={dash?.glossary ?? []}
										/>
									)}
								</section>
							))}
						</div>
					) : null}
				</div>
			</div>
		</div>,
		document.body,
	);
}
