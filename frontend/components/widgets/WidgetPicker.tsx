'use client';

/* The Widget library picker of a person's own dashboard (owner, 13 Nov 2026: "the widget library should not be in the
   navbar, but only show when I want to select a widget in a custom dashboard"). Search the governed widgets you may
   use — approved forecasts included, each one a widget of its own — see the picked one live in your own scope with
   its filters, and add it: the registry saves your configuration (an instance) and places it on this dashboard (a
   placement, which also writes the dashboard's tile reference). Every figure is a row of a server result; nothing is
   computed here. The whole library stays one link away ("Browse all").

   It looks like Home's widget library (owner, 18 Nov 2026: "both on the Prioritization column and on the custom
   dashboards"): a gallery of live previews with Add on each card on the left, the dashboard's own widgets on the right,
   and the picked widget's filters under them. */

import Link from 'next/link';
import { useEffect, useMemo, useRef, useState } from 'react';
import { getJson, sendJson } from '@/components/packs/tiles';
import styles from '@/components/packs/packs.module.css';
import type {
	Library,
	ScopeOptions,
	WidgetInstance,
	WidgetResult,
	WidgetSummary,
} from '@/types/widgets';
import { CATEGORY_TEXT, Controls, newKey, type Config } from './WidgetLibrary';
import { WidgetRenderer } from './WidgetRenderer';
import lib from '@/components/work/widgetLibrary.module.css';
import w from './widgets.module.css';
import { plainError } from '@/lib/failText';

const API = '/api/widgets';

/** One widget's live preview, read when its card scrolls into view (the default filters). */
function CardPreview({ lid }: { lid: string }) {
	const ref = useRef<HTMLDivElement>(null);
	const [seen, setSeen] = useState(false);
	const [result, setResult] = useState<WidgetResult | null>(null);
	useEffect(() => {
		const el = ref.current;
		if (!el) return;
		const io = new IntersectionObserver(
			(e) => e.some((x) => x.isIntersecting) && setSeen(true),
		);
		io.observe(el);
		return () => io.disconnect();
	}, []);
	useEffect(() => {
		if (!seen) return;
		let live = true;
		sendJson<WidgetResult>(`${API}/preview`, 'POST', { logical_id: lid, config: {} })
			.then((r) => live && setResult(r))
			.catch(() => undefined);
		return () => {
			live = false;
		};
	}, [seen, lid]);
	return (
		<div ref={ref} className={lib.preview} aria-hidden="true">
			<div className={lib.previewInner}>
				{result ? <WidgetRenderer result={result} mode="compact" /> : null}
			</div>
		</div>
	);
}

export function WidgetPicker({
	dashboardId,
	onDashboard = [],
	onAdded,
	onClose,
}: {
	dashboardId: string;
	/** the titles of the tiles already on this dashboard, in their order */
	onDashboard?: string[];
	/** after a widget was placed (the dashboard reloads) */
	onAdded: () => void;
	onClose: () => void;
}) {
	const [q, setQ] = useState('');
	const [lib_, setLib] = useState<Library | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [scope, setScope] = useState<ScopeOptions | null>(null);
	const [picked, setPicked] = useState<string | null>(null);
	const [config, setConfig] = useState<Config>({});
	const [added, setAdded] = useState<string[]>([]);
	const [busy, setBusy] = useState<string | null>(null);

	useEffect(() => {
		const t = setTimeout(() => {
			getJson<Library>(`${API}/definitions?${new URLSearchParams({ q, page_size: '50' })}`)
				.then((l) => {
					setLib(l);
					setError(null);
				})
				.catch((e: Error) => setError(plainError(e)));
		}, 200);
		return () => clearTimeout(t);
	}, [q]);
	useEffect(() => {
		getJson<ScopeOptions>(`${API}/scope-options`)
			.then(setScope)
			.catch(() => setScope({ entities: [], units: [] }));
	}, []);

	// only what can sit on a dashboard; approved forecasts first, then the library's order
	const defs = useMemo(
		() =>
			(lib_?.definitions ?? [])
				.filter((d) => d.allowed_placements.includes('dashboard') && !d.retired)
				.sort((a, b) => Number(b.origin === 'derived') - Number(a.origin === 'derived')),
		[lib_],
	);
	const def: WidgetSummary | undefined = defs.find((d) => d.logical_id === picked);
	const name = (lid: string) => defs.find((d) => d.logical_id === lid)?.display_name ?? lid;

	const add = async (d: WidgetSummary, cfg: Config) => {
		setBusy(d.logical_id);
		setError(null);
		try {
			const inst = await sendJson<WidgetInstance>(`${API}/instances`, 'POST', {
				logical_id: d.logical_id,
				config: cfg,
				idempotency_key: newKey(),
			});
			await sendJson(`${API}/placements`, 'POST', {
				instance_id: inst.instance_id,
				host_kind: 'user_dashboard',
				host_ref: dashboardId,
				density: 'compact',
				idempotency_key: newKey(),
			});
			setAdded((a) => [...a, d.logical_id]);
			onAdded();
		} catch (e) {
			setError((e as Error).message);
		}
		setBusy(null);
	};

	const column = [...onDashboard, ...added.map(name)];
	return (
		<div className={styles.dialogForm}>
			<h2 className={styles.dialogTitle}>Widget library</h2>
			<p className={styles.dialogText}>
				Pick the widgets of this dashboard: governed widgets you may use, each shown with
				your own figures. Arrange them on the dashboard itself.
			</p>
			{error && <p className={styles.error}>{error}</p>}
			<div className={lib.layout}>
				<section aria-labelledby="wp-lib" className={lib.library}>
					<h3 id="wp-lib" className={lib.h}>
						Library
					</h3>
					<input
						type="search"
						className={styles.input}
						value={q}
						onChange={(e) => setQ(e.target.value)}
						placeholder="Search by question, figure or name"
						aria-label="Search widgets"
					/>
					{!lib_ && !error && <div className={styles.skeleton} style={{ height: 120 }} />}
					{lib_ && defs.length === 0 && (
						<p className={styles.dialogText}>
							{q
								? 'No widget answers that yet. Try other words.'
								: 'No widget is open to you yet.'}
						</p>
					)}
					<ul className={lib.grid} aria-label="Widgets">
						{defs.map((d) => {
							const n = added.filter((x) => x === d.logical_id).length;
							const on = d.logical_id === picked;
							return (
								<li
									key={d.logical_id}
									className={`${lib.card} ${n ? lib.cardOn : ''} ${on ? lib.cardPicked : ''}`}
								>
									<button
										type="button"
										className={lib.pick}
										aria-pressed={on}
										title="Set its filters before you add it"
										onClick={() => {
											setPicked(on ? null : d.logical_id);
											setConfig({});
										}}
									>
										<CardPreview lid={d.logical_id} />
										<span className={lib.meta}>
											<b>{d.display_name}</b>
											<span>
												{d.origin === 'derived'
													? 'Approved forecast'
													: (CATEGORY_TEXT[d.category] ?? d.category)}
												{' · '}
												{d.business_question}
											</span>
										</span>
									</button>
									<button
										type="button"
										className={n ? styles.btn : styles.btnDark}
										disabled={busy === d.logical_id}
										aria-label={`Add ${d.display_name}`}
										onClick={() => void add(d, {})}
									>
										{busy === d.logical_id
											? 'Adding…'
											: n
												? '✓ On your dashboard · add again'
												: 'Add'}
									</button>
								</li>
							);
						})}
					</ul>
				</section>
				<section aria-labelledby="wp-col" className={lib.column}>
					<h3 id="wp-col" className={lib.h}>
						Your dashboard
					</h3>
					{column.length ? (
						<ol className={lib.colList}>
							{column.map((t, i) => (
								<li key={`${t}-${i}`}>
									<span>{i + 1}</span>
									<b data-no-translate>{t}</b>
								</li>
							))}
						</ol>
					) : (
						<p className={styles.dialogText}>Nothing on this dashboard yet.</p>
					)}
					{def ? (
						<div className={lib.filters} aria-live="polite">
							<b>{def.display_name}</b>
							<span className={styles.dialogText}>Add it with its own filters</span>
							<Controls
								def={def}
								config={config}
								scope={scope}
								onChange={setConfig}
							/>
							<button
								type="button"
								className={styles.btnDark}
								disabled={busy === def.logical_id}
								onClick={() => void add(def, config)}
							>
								Add with these filters
							</button>
						</div>
					) : null}
					<div className={lib.actions}>
						<Link href="/widgets" className={styles.btn}>
							Browse all widgets
						</Link>
						<button type="button" className={styles.btn} onClick={onClose}>
							{added.length ? 'Done' : 'Close'}
						</button>
					</div>
				</section>
			</div>
		</div>
	);
}
