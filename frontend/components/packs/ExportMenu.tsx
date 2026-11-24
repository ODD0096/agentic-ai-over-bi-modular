'use client';

/* Export from a dashboard: this dashboard or all of them as a PowerPoint deck designed slide by slide by an agent with
   SlidePoise (in the background, kept under Reports; owner, 18 Nov 2026), or a weekly report on a schedule. Only when the
   deck runner on the host cannot make it now does Export fall back to the quick deck drawn on the server from the tiles'
   own queries, which downloads in a second or two. */

import { useEffect, useRef, useState } from 'react';
import styles from './reports.module.css';
import { fq } from './tiles';
import { StylePicker } from './StylePicker';

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

export function ScheduleDialog({
	dashboards,
	initial,
	period,
	filters,
	onClose,
	onDone,
}: {
	dashboards: { id: string; title: string }[];
	initial: string[];
	period: string;
	filters: string;
	onClose: () => void;
	onDone: (msg: string) => void;
}) {
	const [title, setTitle] = useState('Weekly report');
	// null until the person changes the choice: the default (this dashboard, else all) follows the list as it loads,
	// so a dialog opened before the dashboards arrive does not keep an empty choice
	const [picked, setIds] = useState<string[] | null>(null);
	const ids = picked ?? (initial.length ? initial : dashboards.map((d) => d.id));
	const [weekday, setWeekday] = useState(0);
	const [hour, setHour] = useState(7);
	const [per, setPer] = useState(period);
	// the organisation's own periods (e.g. MoM, 3M, QTD, YTD for a bank)
	const [periods, setPeriods] = useState<{ value: string; label: string }[]>([]);
	useEffect(() => {
		fetch('/api/packs/dashboards', { cache: 'no-store' })
			.then((r) => (r.ok ? r.json() : null))
			.then((c) => {
				if (!c) return;
				setPeriods(c.periods ?? []);
				setPer((p) => p || c.default_period || '');
			})
			.catch(() => undefined);
	}, []);
	const [style, setStyle] = useState('');
	// who writes the weekly deck (never the instant deck): Opus 5.5 by default, or SlidePoise
	const [engine, setEngine] = useState<'opus' | 'slidepoise'>('opus');
	const [slideCount, setSlideCount] = useState(10);
	const [err, setErr] = useState<string | null>(null);
	const tz =
		typeof Intl !== 'undefined' ? Intl.DateTimeFormat().resolvedOptions().timeZone : 'UTC';
	const save = async () => {
		setErr(null);
		const res = await fetch('/api/packs/reports/schedules', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({
				title,
				dashboards: ids,
				period: per,
				// every filter of the organisation's dashboards (e.g. region and product)
				filters: fq(filters),
				weekday,
				hour,
				tz,
				style: style || null,
				engine,
				slides: slideCount,
			}),
		});
		if (!res.ok) {
			const b = await res.json().catch(() => ({}));
			setErr(typeof b.detail === 'string' ? b.detail : 'The report could not be scheduled.');
			return;
		}
		onDone(
			`Scheduled: every ${DAYS[weekday]} at ${String(hour).padStart(2, '0')}:00. The decks appear under Reports.`,
		);
	};
	return (
		<div className={styles.scrim} onClick={onClose}>
			<div
				className={styles.dialog}
				role="dialog"
				aria-modal="true"
				aria-label="Weekly report"
				onClick={(e) => e.stopPropagation()}
			>
				<h2>Weekly report</h2>
				<div className={styles.group}>
					<label className={styles.field}>
						Name
						<input
							className={styles.input}
							value={title}
							onChange={(e) => setTitle(e.target.value)}
						/>
					</label>
					<fieldset className={styles.field} style={{ border: 0, padding: 0, margin: 0 }}>
						<legend style={{ marginBottom: 6 }}>Dashboards in the deck</legend>
						<div className={styles.checks}>
							{dashboards.map((d) => (
								<label key={d.id} className={styles.row} style={{ gap: 6 }}>
									<input
										type="checkbox"
										checked={ids.includes(d.id)}
										onChange={(e) =>
											setIds(
												e.target.checked
													? [...ids, d.id]
													: ids.filter((i) => i !== d.id),
											)
										}
									/>
									{d.title}
								</label>
							))}
						</div>
					</fieldset>
				</div>
				<div className={styles.group}>
					<div className={styles.row}>
						<label className={styles.field} style={{ flex: 1 }}>
							Every
							<select
								className={styles.input}
								value={weekday}
								onChange={(e) => setWeekday(Number(e.target.value))}
							>
								{DAYS.map((d, i) => (
									<option key={d} value={i}>
										{d}
									</option>
								))}
							</select>
						</label>
						<label className={styles.field} style={{ flex: 1 }}>
							At
							<select
								className={styles.input}
								value={hour}
								onChange={(e) => setHour(Number(e.target.value))}
							>
								{Array.from({ length: 24 }, (_, h) => (
									<option key={h} value={h}>
										{String(h).padStart(2, '0')}:00
									</option>
								))}
							</select>
						</label>
						<label className={styles.field} style={{ flex: 1 }}>
							Period
							<select
								className={styles.input}
								value={per}
								onChange={(e) => setPer(e.target.value)}
							>
								{periods.map((p) => (
									<option key={p.value} value={p.value}>
										{p.label}
									</option>
								))}
							</select>
						</label>
					</div>
					<StylePicker value={style} onChange={setStyle} />
					<div className={styles.row}>
						<label className={styles.field}>
							Made by
							<select
								className={styles.input}
								value={engine}
								onChange={(e) => setEngine(e.target.value as 'opus' | 'slidepoise')}
							>
								<option value="opus">Opus 5.5 (a few minutes)</option>
								<option value="slidepoise">SlidePoise (about 30 minutes)</option>
							</select>
						</label>
						<label className={styles.field}>
							Slides
							<select
								className={styles.input}
								value={slideCount}
								onChange={(e) => setSlideCount(Number(e.target.value))}
							>
								{Array.from({ length: 13 }, (_, k) => k + 3).map((n) => (
									<option key={n} value={n}>
										{n}
									</option>
								))}
							</select>
						</label>
					</div>
					<span className={styles.muted}>
						Time zone {tz}. The deck is kept in the platform under Reports; nothing is
						sent by email.
					</span>
				</div>
				{err && (
					<span style={{ color: 'var(--ff-bad-text)', fontSize: '0.84rem' }}>{err}</span>
				)}
				<div className={styles.end}>
					<button type="button" className={styles.ghost} onClick={onClose}>
						Cancel
					</button>
					<button
						type="button"
						className={styles.primary}
						disabled={!ids.length || title.trim().length < 3}
						onClick={save}
					>
						Schedule
					</button>
				</div>
			</div>
		</div>
	);
}

export function ExportMenu({
	dashboardId,
	dashboards,
	period,
	filters,
}: {
	dashboardId?: string;
	dashboards: { id: string; title: string }[];
	period: string;
	filters: string;
}) {
	const [open, setOpen] = useState(false);
	const [scheduling, setScheduling] = useState(false);
	const [toast, setToast] = useState<string | null>(null);
	const [exportStyle, setExportStyle] = useState('');
	// how the titles and takeaways are written: from the data (fastest), or in a writing style picked below
	const [styled, setStyled] = useState(false);
	// whether the deck runner can make a deck now (null while asking); a request made while it is down waits
	const [designer, setDesigner] = useState<boolean | null>(null);
	// who makes the deck: Opus 5.5 writes it directly (minutes), or SlidePoise designs it slide by slide (~20 min)
	const [engine, setEngine] = useState<'opus' | 'slidepoise'>('opus');
	// how many slides the agent makes, whatever the number of tiles
	const [slideCount, setSlideCount] = useState(10);
	const engineNote =
		engine === 'opus'
			? 'written by Opus 5.5, in Reports in a few minutes'
			: 'designed with SlidePoise, in Reports in ~20 min';
	const ref = useRef<HTMLDivElement>(null);
	const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
	const say = (msg: string, ms = 6000) => {
		setToast(msg);
		clearTimeout(timer.current);
		timer.current = setTimeout(() => setToast(null), ms);
	};
	useEffect(() => () => clearTimeout(timer.current), []);
	useEffect(() => {
		if (!open) return;
		fetch('/api/packs/designed-decks', { cache: 'no-store' })
			.then((r) => (r.ok ? r.json() : null))
			.then((b) => setDesigner(Boolean(b?.runner?.ready)))
			.catch(() => setDesigner(false));
	}, [open]);
	useEffect(() => {
		if (!open) return;
		const away = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOpen(false);
		window.addEventListener('mousedown', away);
		return () => window.removeEventListener('mousedown', away);
	}, [open]);
	const style = styled ? exportStyle : '';
	const design = async (ids: string[]) => {
		setOpen(false);
		const r = await fetch('/api/packs/designed-decks', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({
				dashboards: ids,
				period,
				filters: fq(filters),
				engine,
				slides: slideCount,
				...(style ? { style } : {}),
			}),
		}).catch(() => null);
		const body = r ? await r.json().catch(() => ({})) : {};
		say(
			r?.ok
				? engine === 'opus'
					? 'Opus 5.5 is writing your deck; find it in Reports in a few minutes.'
					: 'Your deck is being designed slide by slide with SlidePoise; find it in Reports in about 20 minutes.'
				: typeof body.detail === 'string'
					? body.detail
					: 'The deck could not be asked for.',
			8000,
		);
	};
	// the deck is always written by an agent (owner, 19 Nov 2026): never the instant deck; when the runner is down the
	// request waits in the queue and starts when it is back
	const item = (ids: string[], label: string, note: string) => (
		<button
			type="button"
			className={styles.menuItem}
			role="menuitem"
			onClick={() => design(ids)}
		>
			{label}
			<small>
				{note}; {engineNote}
				{designer === false
					? ' (the deck runner is not reachable now; it starts when it is back)'
					: ''}
			</small>
		</button>
	);
	return (
		<div className={styles.exportWrap} ref={ref}>
			<button
				type="button"
				className={styles.exportBtn}
				aria-expanded={open}
				onClick={() => setOpen((o) => !o)}
			>
				Export
			</button>
			{open && (
				<div className={styles.menu} role="menu" aria-label="Export">
					<div className={styles.menuStyle}>
						<span id="ff-export-engine">Made by</span>
						<div
							className={styles.seg}
							role="radiogroup"
							aria-labelledby="ff-export-engine"
						>
							<button
								type="button"
								role="radio"
								aria-checked={engine === 'opus'}
								className={engine === 'opus' ? styles.segOn : styles.segItem}
								onClick={() => setEngine('opus')}
							>
								Opus 5.5
							</button>
							<button
								type="button"
								role="radio"
								aria-checked={engine === 'slidepoise'}
								className={engine === 'slidepoise' ? styles.segOn : styles.segItem}
								onClick={() => setEngine('slidepoise')}
							>
								SlidePoise
							</button>
						</div>
						<small>
							{engine === 'opus'
								? 'Opus writes the slides directly; fast.'
								: 'Designed slide by slide, then rebuilt as native PowerPoint; slower.'}
						</small>
						<label>
							Slides{' '}
							<select
								value={slideCount}
								onChange={(e) => setSlideCount(Number(e.target.value))}
							>
								{Array.from({ length: 13 }, (_, k) => k + 3).map((n) => (
									<option key={n} value={n}>
										{n}
									</option>
								))}
							</select>
						</label>
					</div>
					<div className={styles.menuStyle}>
						<span id="ff-export-writing">Titles and takeaways</span>
						<div
							className={styles.seg}
							role="radiogroup"
							aria-labelledby="ff-export-writing"
						>
							<button
								type="button"
								role="radio"
								aria-checked={!styled}
								className={!styled ? styles.segOn : styles.segItem}
								onClick={() => setStyled(false)}
							>
								From the data
							</button>
							<button
								type="button"
								role="radio"
								aria-checked={styled}
								className={styled ? styles.segOn : styles.segItem}
								onClick={() => setStyled(true)}
							>
								In a writing style
							</button>
						</div>
						{styled ? (
							<StylePicker
								value={exportStyle}
								onChange={setExportStyle}
								withDefault={false}
							/>
						) : (
							<small>The agent&apos;s own words, from the figures.</small>
						)}
					</div>
					{dashboardId &&
						item([dashboardId], 'This dashboard', 'A PowerPoint of this dashboard')}
					{item(
						dashboards.map((d) => d.id),
						'All dashboards',
						'One PowerPoint of every dashboard',
					)}
					<button
						type="button"
						className={styles.menuItem}
						role="menuitem"
						onClick={() => {
							setOpen(false);
							setScheduling(true);
						}}
					>
						Weekly report…
						<small>The same deck every week, kept under Reports</small>
					</button>
				</div>
			)}
			{scheduling && (
				<ScheduleDialog
					dashboards={dashboards}
					initial={dashboardId ? [dashboardId] : []}
					period={period}
					filters={filters}
					onClose={() => setScheduling(false)}
					onDone={(m) => {
						setScheduling(false);
						say(m);
					}}
				/>
			)}
			{toast && (
				<div className={styles.toast} role="status">
					{toast}
				</div>
			)}
		</div>
	);
}
