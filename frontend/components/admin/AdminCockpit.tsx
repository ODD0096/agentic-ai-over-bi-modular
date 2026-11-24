'use client';

/* Admin → AI Cockpit: the Prioritization column of the start page as a list of widgets the organisation's
   administrator orders, removes and adds (owner, 12 Nov 2026). The catalogue comes from the API (`work/widgets.py`):
   only widgets whose module the organisation uses are offered. Saving asks for a reason and is audited; the API
   checks again that the caller administers this organisation. */

import { useEffect, useState } from 'react';
import { PageHeader } from '@/components/work/ui';
import { useReasonDialog } from '@/components/predict/ReasonDialog';
import { workApi, type HomeWidgetsView } from '@/components/work/api';
import styles from './admin.module.css';
import { plainError } from '@/lib/failText';

export function AdminCockpit() {
	const [v, setV] = useState<HomeWidgetsView | null>(null);
	const [list, setList] = useState<string[]>([]);
	const [error, setError] = useState<string | null>(null);
	const [saving, setSaving] = useState(false);
	const [saved, setSaved] = useState(false);
	const { askReason, reasonDialog } = useReasonDialog();

	useEffect(() => {
		workApi
			.homeWidgets()
			.then((x) => {
				setV(x);
				setList(x.widgets);
			})
			.catch((e: Error) => setError(plainError(e)));
	}, []);

	const byId = new Map((v?.catalogue ?? []).map((w) => [w.id, w]));
	const available = (v?.catalogue ?? []).filter((w) => !list.includes(w.id));
	const changed = !!v && list.join('|') !== v.widgets.join('|');
	const isDefault = !!v && list.join('|') === v.default.join('|');

	const edit = (next: string[]) => {
		setSaved(false);
		setList(next);
	};
	const move = (i: number, d: number) => {
		const next = [...list];
		const j = i + d;
		if (j < 0 || j >= next.length) return;
		[next[i], next[j]] = [next[j]!, next[i]!];
		edit(next);
	};

	// the widget library: which widgets people may pick at all (owner, 12 Nov 2026)
	const [off, setOff] = useState<string[] | null>(null);
	const offNow = off ?? (v?.catalogue ?? []).filter((w) => w.on === false).map((w) => w.id);
	const libChanged =
		!!v &&
		[...offNow].sort().join('|') !==
			(v.catalogue ?? [])
				.filter((w) => w.on === false)
				.map((w) => w.id)
				.sort()
				.join('|');
	const saveLibrary = async () => {
		setError(null);
		try {
			const reason = await askReason('Switch widgets of the widget library on or off', {
				confirm: 'Save',
			});
			setSaving(true);
			const x = await workApi.setWidgetLibrary(offNow, reason);
			setV(x);
			setList(x.widgets);
			setOff(null);
			setSaved(true);
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setError((e as Error).message);
		} finally {
			setSaving(false);
		}
	};

	const save = async () => {
		setError(null);
		try {
			const reason = await askReason('Change the Prioritization column of the AI Cockpit', {
				confirm: 'Save',
			});
			setSaving(true);
			const x = await workApi.setHomeWidgets(list, reason);
			setV(x);
			setList(x.widgets);
			setSaved(true);
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setError((e as Error).message);
		} finally {
			setSaving(false);
		}
	};

	return (
		<div className={styles.page}>
			<PageHeader
				title="Home widgets"
				sub="The widget library people pick their Prioritization column from, and the default column for everyone who has not picked their own. Each widget shows what that person may see."
			/>
			{error && <p className={styles.error}>{error}</p>}
			{!v && !error && <div className={styles.skeleton} />}
			{v && (
				<>
					<section className={styles.panel} aria-labelledby="ck-lib">
						<div className={styles.row} style={{ justifyContent: 'space-between' }}>
							<h2 id="ck-lib">Widget library</h2>
							<span className={styles.muted}>
								People pick their own column from the widgets switched on here.
							</span>
						</div>
						<ul className={styles.widgetList}>
							{v.catalogue.map((w) => {
								const on = !offNow.includes(w.id);
								return (
									<li key={w.id} className={styles.widgetRow}>
										<span className={styles.widgetText}>
											<b>{w.title}</b>
											<span className={styles.muted}>{w.description}</span>
										</span>
										<button
											type="button"
											role="switch"
											aria-checked={on}
											aria-label={`${w.title}: ${on ? 'on' : 'off'}`}
											className={on ? styles.switchOn : styles.switchOff}
											onClick={() =>
												setOff(
													on
														? [...offNow, w.id]
														: offNow.filter((x) => x !== w.id),
												)
											}
										>
											<i />
										</button>
									</li>
								);
							})}
						</ul>
						<div className={styles.row} style={{ justifyContent: 'flex-end' }}>
							<button
								type="button"
								className={styles.primaryBtn}
								disabled={!libChanged || saving}
								onClick={() => void saveLibrary()}
							>
								{saving ? 'Saving…' : 'Save the library'}
							</button>
						</div>
					</section>
					<div className={styles.two}>
						<section className={styles.panel} aria-labelledby="ck-col">
							<div className={styles.row} style={{ justifyContent: 'space-between' }}>
								<h2 id="ck-col">
									Default column
									{v.is_default && !changed ? (
										<span className={styles.tag} style={{ marginLeft: 8 }}>
											Default
										</span>
									) : null}
								</h2>
								<span className={styles.muted}>
									{list.length} {list.length === 1 ? 'widget' : 'widgets'}
								</span>
							</div>
							{list.length ? (
								<ol className={styles.widgetList}>
									{list.map((id, i) => {
										const w = byId.get(id);
										return (
											<li key={id} className={styles.widgetRow}>
												<span className={styles.widgetPos}>{i + 1}</span>
												<span className={styles.widgetText}>
													<b>{w?.title ?? id}</b>
													{w ? (
														<span className={styles.muted}>
															{w.description}
														</span>
													) : null}
												</span>
												<span className={styles.widgetBtns}>
													<button
														type="button"
														className={styles.iconBtn}
														aria-label={`Move ${w?.title ?? id} up`}
														disabled={i === 0}
														onClick={() => move(i, -1)}
													>
														↑
													</button>
													<button
														type="button"
														className={styles.iconBtn}
														aria-label={`Move ${w?.title ?? id} down`}
														disabled={i === list.length - 1}
														onClick={() => move(i, 1)}
													>
														↓
													</button>
													<button
														type="button"
														className={styles.iconBtn}
														aria-label={`Remove ${w?.title ?? id}`}
														onClick={() =>
															edit(list.filter((x) => x !== id))
														}
													>
														×
													</button>
												</span>
											</li>
										);
									})}
								</ol>
							) : (
								<p className={styles.muted}>
									The column is empty. Add a widget from the list.
								</p>
							)}
							<div className={styles.row} style={{ justifyContent: 'flex-end' }}>
								{saved && !changed ? (
									<span className={styles.muted}>Saved.</span>
								) : null}
								<button
									type="button"
									className={styles.pill}
									disabled={isDefault}
									onClick={() => edit(v.default)}
								>
									Back to the default
								</button>
								<button
									type="button"
									className={styles.primaryBtn}
									disabled={!changed || saving}
									onClick={() => void save()}
								>
									{saving ? 'Saving…' : 'Save'}
								</button>
							</div>
						</section>
						<section className={styles.panel} aria-labelledby="ck-add">
							<h2 id="ck-add">Add widget</h2>
							{available.length ? (
								<ul className={styles.widgetList}>
									{available.map((w) => (
										<li key={w.id} className={styles.widgetRow}>
											<span className={styles.widgetText}>
												<b>{w.title}</b>
												<span className={styles.muted}>
													{w.description}
												</span>
											</span>
											<button
												type="button"
												className={styles.pill}
												aria-label={`Add ${w.title}`}
												onClick={() => edit([...list, w.id])}
											>
												Add
											</button>
										</li>
									))}
								</ul>
							) : (
								<p className={styles.muted}>Every widget is in the column.</p>
							)}
						</section>
					</div>
				</>
			)}
			{reasonDialog}
		</div>
	);
}
