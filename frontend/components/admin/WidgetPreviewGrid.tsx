'use client';

/* Admin → Widgets, "Previews" (owner, 19 Nov 2026: "show me the previews of the widgets here"): every definition of the
   registry as a card with its live preview, drawn by the same renderer as the Widget library. A published widget
   shows its published revision; one not published yet shows its latest draft (editors only, checked by the API).
   Each preview is a real result in the administrator's own scope (POST /api/widgets/preview), two at a time; a widget
   that cannot show figures says why (WidgetStatus), nothing is filled in. A widget with a prediction choice (the one
   forecast widget, owner 19 Nov 2026: "the same widget, another variable") has a picker on its card: the
   organisation's approved forecasts (scope-options); without a choice it shows the first and says so. */

import { useEffect, useRef, useState } from 'react';
import { getJson, sendJson } from '@/components/packs/tiles';
import { WidgetRenderer } from '@/components/widgets/WidgetRenderer';
import type { AdminDefinition, ScopeOptions, WidgetResult } from '@/types/widgets';
import styles from './admin.module.css';

const LIFECYCLE: Record<string, string> = {
	draft: 'Draft',
	validated: 'Validated',
	published: 'Published',
	superseded: 'Superseded',
	retired: 'Retired',
};

type Got = WidgetResult | { error: string };

/** The name of a definition's prediction filter, if it has one. */
const predictionField = (d: AdminDefinition) =>
	Object.entries(d.filter_schema ?? {}).find(([, f]) => f.type === 'prediction')?.[0] ?? null;

export function WidgetPreviewGrid({
	definitions,
	selected,
	onOpen,
}: {
	definitions: AdminDefinition[];
	selected: string | null;
	onOpen: (id: string) => void;
}) {
	const [got, setGot] = useState<Record<string, Got>>({});
	const asked = useRef(new Set<string>());
	// the prediction chosen per widget, and the approved forecasts to choose from
	const [pick, setPick] = useState<Record<string, string>>({});
	const [predictions, setPredictions] = useState<NonNullable<ScopeOptions['predictions']>>([]);
	const wantsPrediction = definitions.some((d) => predictionField(d));
	useEffect(() => {
		if (!wantsPrediction) return;
		getJson<ScopeOptions>('/api/widgets/scope-options')
			.then((o) => setPredictions(o.predictions ?? []))
			.catch(() => setPredictions([]));
	}, [wantsPrediction]);
	useEffect(() => {
		const todo = definitions
			.filter((d) => !d.preview_blocked)
			.map((d) => {
				const rev = d.published_revision ?? d.latest_revision;
				return { d, rev, k: `${d.logical_id}:${rev}:${pick[d.logical_id] ?? ''}` };
			})
			.filter(({ k }) => !asked.current.has(k));
		todo.forEach(({ k }) => asked.current.add(k));
		let alive = true;
		const asking = asked.current;
		// the requests under way: a cleanup drops their answers, so they must be asked again too
		const flying = new Set<string>();
		const worker = async () => {
			for (let job = todo.shift(); job && alive; job = todo.shift()) {
				const { d, rev, k } = job;
				const field = predictionField(d);
				flying.add(k);
				try {
					const r = await sendJson<WidgetResult>('/api/widgets/preview', 'POST', {
						logical_id: d.logical_id,
						revision: rev,
						config: field && pick[d.logical_id] ? { [field]: pick[d.logical_id] } : {},
					});
					if (alive) setGot((m) => ({ ...m, [d.logical_id]: r }));
				} catch (e) {
					if (alive)
						setGot((m) => ({ ...m, [d.logical_id]: { error: (e as Error).message } }));
				} finally {
					flying.delete(k);
				}
			}
		};
		void worker();
		void worker();
		return () => {
			alive = false;
			// unfinished ones, waiting or under way, are asked again next time
			todo.forEach(({ k }) => asking.delete(k));
			flying.forEach((k) => asking.delete(k));
		};
	}, [definitions, pick]);
	// the widgets that can be drawn here first, the ones that cannot (and say why) after them; registry order otherwise
	const shown = [...definitions].sort(
		(a, b) => Number(Boolean(a.preview_blocked)) - Number(Boolean(b.preview_blocked)),
	);
	return (
		<ul className={styles.previewGrid} aria-label="Widget previews">
			{shown.map((d) => {
				const r = got[d.logical_id];
				const rev = d.published_revision ?? d.latest_revision;
				return (
					<li
						key={d.logical_id}
						className={
							selected === d.logical_id ? styles.previewCardOn : styles.previewCard
						}
						aria-label={`${d.logical_id} ${d.display_name}`}
					>
						<div className={styles.previewHead}>
							<div>
								<b>{d.logical_id}</b> {d.display_name}
								<div className={styles.muted}>
									{d.retired
										? 'Retired'
										: d.published_revision
											? `Published · revision ${d.published_revision}`
											: `Not published · revision ${rev} ${(LIFECYCLE[d.latest_status] ?? d.latest_status).toLowerCase()}`}
								</div>
							</div>
							<button
								type="button"
								className={selected === d.logical_id ? styles.pillOn : styles.pill}
								onClick={() => onOpen(d.logical_id)}
							>
								{selected === d.logical_id ? 'Close' : 'Open'}
							</button>
						</div>
						{predictionField(d) && !d.preview_blocked && predictions.length > 0 && (
							<label className={styles.previewPick}>
								Prediction
								<select
									value={pick[d.logical_id] ?? predictions[0]?.value ?? ''}
									onChange={(e) => {
										const v = e.target.value;
										setGot((m) => {
											const n = { ...m };
											delete n[d.logical_id];
											return n;
										});
										setPick((m) => ({ ...m, [d.logical_id]: v }));
									}}
								>
									{predictions.map((o) => (
										<option key={o.value} value={o.value}>
											{o.label}
										</option>
									))}
								</select>
								<span className={styles.muted}>
									{predictions.length} approved forecasts
								</span>
							</label>
						)}
						<div
							className={
								d.preview_blocked ? styles.previewBodyBlocked : styles.previewBody
							}
						>
							{d.preview_blocked ? (
								/* the approver sees what they approve without the figures they may not
								   read (screen audit 20 Nov 2026): the definition, not the data */
								<div className={styles.muted}>
									<p>
										<b>Definition preview.</b> A {d.visualization} from{' '}
										{d.provider.kind} <code>{d.provider.ref}</code>
										{d.business_question
											? `, answering "${d.business_question}"`
											: ''}
										. Owner: {d.owner || 'not named'}. Shown on:{' '}
										{d.allowed_placements.join(', ') || 'nowhere yet'}.
									</p>
									<p>
										Its figures are not drawn here: this widget{' '}
										{d.preview_blocked}. People who hold that access see them
										once it is published.
									</p>
								</div>
							) : r === undefined ? (
								<p className={styles.muted}>Reading the figures…</p>
							) : 'error' in r ? (
								<p className={styles.muted}>No preview: {r.error}</p>
							) : (
								<WidgetRenderer result={r} mode="compact" />
							)}
						</div>
						<p className={styles.muted}>
							{d.usage.instances} saved ·{' '}
							{Object.values(d.usage.placements).reduce((a, b) => a + b, 0)} placed
							{d.validation ? ` · validation ${d.validation.status}` : ''}
						</p>
					</li>
				);
			})}
		</ul>
	);
}
