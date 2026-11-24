'use client';

/* The widget library (owner, 12 Nov 2026): people browse the widgets their administrator switched on, each with a
   live preview of what it shows them, and add or remove them from their own Prioritization column; the column's
   order is set beside it. Until they save they follow the organisation's default column (Admin → AI Cockpit). */

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { Dialog } from '@/components/fpa/ui';
import styles from '@/components/admin/admin.module.css';
import { workApi, type MyWidgetsView } from './api';
import { PrioritizationWidgets } from './PrioritizationColumn';
import type { HomeOverview } from './types';
import lib from './widgetLibrary.module.css';
import { plainError } from '@/lib/failText';

export function EditWidgetsDialog({
	h,
	onClose,
	onSaved,
}: {
	h: HomeOverview;
	onClose: () => void;
	onSaved: () => void;
}) {
	const [v, setV] = useState<MyWidgetsView | null>(null);
	const [list, setList] = useState<string[]>([]);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);

	useEffect(() => {
		workApi
			.myWidgets()
			.then((x) => {
				setV(x);
				setList(x.widgets);
			})
			.catch((e: Error) => setError(plainError(e)));
	}, []);

	const byId = new Map((v?.catalogue ?? []).map((w) => [w.id, w]));
	const changed = !!v && list.join('|') !== v.widgets.join('|');
	const move = (i: number, d: number) => {
		const next = [...list];
		const j = i + d;
		if (j < 0 || j >= next.length) return;
		[next[i], next[j]] = [next[j]!, next[i]!];
		setList(next);
	};
	const run = async (f: () => Promise<MyWidgetsView>) => {
		setBusy(true);
		setError(null);
		try {
			const x = await f();
			setV(x);
			setList(x.widgets);
			onSaved();
			onClose();
		} catch (e) {
			setError((e as Error).message);
		} finally {
			setBusy(false);
		}
	};

	return (
		<Dialog
			title="Widget library"
			sub={
				v?.follows_organisation
					? "Pick the widgets of your Prioritization column. Until you save, it follows your organisation's default."
					: 'Your own Prioritization column. Your organisation’s default stays one click away.'
			}
			onClose={onClose}
			side
		>
			{error && <p className={styles.error}>{error}</p>}
			{!v && !error && <div className={styles.skeleton} />}
			{v && (
				<div className={lib.layout}>
					<section aria-labelledby="wl-lib" className={lib.library}>
						<h2 id="wl-lib" className={lib.h}>
							Library
						</h2>
						<ul className={lib.grid}>
							{v.catalogue.map((w) => {
								const inCol = list.includes(w.id);
								return (
									<li
										key={w.id}
										className={`${lib.card} ${inCol ? lib.cardOn : ''}`}
									>
										<div className={lib.preview} aria-hidden="true">
											<div className={lib.previewInner}>
												<PrioritizationWidgets
													h={{
														...h,
														prioritization_widgets: [w.id],
														prioritization_forecasts: w.card
															? {
																	...h.prioritization_forecasts,
																	[w.id]: w.card,
																}
															: h.prioritization_forecasts,
													}}
												/>
											</div>
										</div>
										<div className={lib.meta}>
											<b>{w.title}</b>
											<span>{w.description}</span>
										</div>
										<button
											type="button"
											className={inCol ? styles.pill : styles.primaryBtn}
											aria-label={
												inCol ? `Remove ${w.title}` : `Add ${w.title}`
											}
											onClick={() =>
												setList(
													inCol
														? list.filter((x) => x !== w.id)
														: [...list, w.id],
												)
											}
										>
											{inCol ? '✓ In your column' : 'Add'}
										</button>
									</li>
								);
							})}
						</ul>
					</section>
					<section aria-labelledby="wl-col" className={lib.column}>
						<h2 id="wl-col" className={lib.h}>
							Your column
						</h2>
						{list.length ? (
							<ol className={styles.widgetList}>
								{list.map((id, i) => (
									<li key={id} className={styles.widgetRow}>
										<span className={styles.widgetPos}>{i + 1}</span>
										<span className={styles.widgetText}>
											<b>{byId.get(id)?.title ?? id}</b>
										</span>
										<span className={styles.widgetBtns}>
											<button
												type="button"
												className={styles.iconBtn}
												aria-label={`Move ${byId.get(id)?.title ?? id} up`}
												disabled={i === 0}
												onClick={() => move(i, -1)}
											>
												↑
											</button>
											<button
												type="button"
												className={styles.iconBtn}
												aria-label={`Move ${byId.get(id)?.title ?? id} down`}
												disabled={i === list.length - 1}
												onClick={() => move(i, 1)}
											>
												↓
											</button>
										</span>
									</li>
								))}
							</ol>
						) : (
							<p className={styles.muted}>Add widgets from the library.</p>
						)}
						<div className={lib.actions}>
							<button
								type="button"
								className={styles.primaryBtn}
								disabled={!changed || busy}
								onClick={() => void run(() => workApi.setMyWidgets(list))}
							>
								{busy ? 'Saving…' : 'Save'}
							</button>
							<button
								type="button"
								className={styles.pill}
								disabled={busy || v.follows_organisation}
								onClick={() => void run(() => workApi.resetMyWidgets())}
							>
								Use my organisation’s default
							</button>
							{v.is_admin ? (
								<Link href="/admin/cockpit" className={styles.pill}>
									Manage the library…
								</Link>
							) : null}
						</div>
					</section>
				</div>
			)}
		</Dialog>
	);
}
