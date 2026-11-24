'use client';

/* Create or edit a schedule (AUT-01): which of the organisation's dashboards go into the report, for which period
   and filters, when (day, time, time zone) and for whom. */

import { useState } from 'react';
import { DAYS, FilterPickers, PeoplePicker, PeriodPicker, TIMEZONES, api, userZone } from './shared';
import type { Catalog, Overview, Schedule } from './types';
import styles from './automation.module.css';

type Draft = Omit<Schedule, 'id' | 'owner_id' | 'pending_instruction' | 'next_run_at' | 'last_run_at' | 'scope_text'>;

export function ScheduleForm({
	data,
	catalog,
	editing,
	onDone,
	onCancel,
}: {
	data: Overview;
	catalog: Catalog;
	editing: Schedule | null;
	onDone: (msg: string) => void;
	onCancel: () => void;
}) {
	const [d, setD] = useState<Draft>(() => {
		const empty: Draft = {
			name: 'Weekly report',
			dashboards: [],
			period: catalog.default_period,
			filters: {},
			style: null,
			recurrence: 'weekly',
			days: [0],
			month_day: 1,
			at_time: '08:00',
			tz: userZone(),
			recipients: [],
			approvers: [data.me.id],
			requires_approval: true,
			enabled: true,
		};
		return editing ? { ...empty, ...editing } : empty;
	});
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((cur) => ({ ...cur, [k]: v }));
	const zones = Array.from(new Set([...TIMEZONES, userZone(), d.tz]));

	const save = async () => {
		setBusy(true);
		setError(null);
		try {
			if (editing) await api(`schedules/${editing.id}`, 'PUT', d);
			else await api('schedules', 'POST', d);
			onDone(editing ? 'Schedule saved.' : 'Schedule created.');
		} catch (e) {
			setError(e instanceof Error ? e.message : 'The schedule was not saved');
		} finally {
			setBusy(false);
		}
	};

	return (
		<form
			className={styles.form}
			onSubmit={(e) => {
				e.preventDefault();
				void save();
			}}
		>
			<h3 className={styles.h3}>{editing ? 'Edit schedule' : 'New schedule'}</h3>
			<div className={styles.formGrid}>
				<label>
					<span>Name</span>
					<input value={d.name} maxLength={80} required onChange={(e) => set('name', e.target.value)} />
				</label>
				<PeriodPicker catalog={catalog} value={d.period} onChange={(v) => set('period', v)} label="Period" />
				<FilterPickers catalog={catalog} value={d.filters} onChange={(v) => set('filters', v)} />
				<label>
					<span>Writing style</span>
					<select value={d.style ?? ''} onChange={(e) => set('style', e.target.value || null)}>
						<option value="">Plain (as the dashboards say it)</option>
						{catalog.styles.map((s) => (
							<option key={s.value} value={s.value}>
								{s.label}
							</option>
						))}
					</select>
				</label>
				<label>
					<span>Repeats</span>
					<select value={d.recurrence} onChange={(e) => set('recurrence', e.target.value as Draft['recurrence'])}>
						<option value="daily">Every day</option>
						<option value="weekly">Weekly</option>
						<option value="monthly">Monthly</option>
					</select>
				</label>
				{d.recurrence === 'monthly' && (
					<label>
						<span>Day of the month</span>
						<input type="number" min={1} max={31} value={d.month_day} onChange={(e) => set('month_day', Math.min(31, Math.max(1, Number(e.target.value) || 1)))} />
						<small>Day 31 runs on the last day of shorter months.</small>
					</label>
				)}
				<label>
					<span>Time</span>
					<input type="time" value={d.at_time} required onChange={(e) => set('at_time', e.target.value)} />
				</label>
				<label>
					<span>Time zone</span>
					<select value={d.tz} onChange={(e) => set('tz', e.target.value)}>
						{zones.map((z) => (
							<option key={z} value={z}>
								{z}
							</option>
						))}
					</select>
				</label>
			</div>
			<fieldset className={styles.people}>
				<legend>Dashboards in the report</legend>
				{catalog.dashboards.map((x) => {
					const on = d.dashboards.includes(x.id);
					return (
						<label key={x.id} className={on ? styles.chipOn : styles.chip}>
							<input
								type="checkbox"
								checked={on}
								onChange={(e) => set('dashboards', e.target.checked ? [...d.dashboards, x.id] : d.dashboards.filter((i) => i !== x.id))}
							/>
							<span>{x.title}</span>
						</label>
					);
				})}
			</fieldset>
			<p className={styles.muted}>{d.dashboards.length ? `${d.dashboards.length} chosen.` : 'None chosen: the report covers all your dashboards.'}</p>
			{d.recurrence === 'weekly' && (
				<fieldset className={styles.days}>
					<legend>On</legend>
					{DAYS.map((label, i) => {
						const on = d.days.includes(i);
						return (
							<label key={label} className={on ? styles.chipOn : styles.chip}>
								<input
									type="checkbox"
									checked={on}
									onChange={(e) => set('days', e.target.checked ? [...d.days, i].sort() : d.days.filter((x) => x !== i))}
								/>
								{label}
							</label>
						);
					})}
				</fieldset>
			)}
			<PeoplePicker people={data.people} value={d.recipients} onChange={(v) => set('recipients', v)} label="Delivered to" />
			<label className={styles.check}>
				<input type="checkbox" checked={d.requires_approval} onChange={(e) => set('requires_approval', e.target.checked)} />
				<span>Approve each report before it is delivered</span>
			</label>
			{d.requires_approval && <PeoplePicker people={data.people} value={d.approvers} onChange={(v) => set('approvers', v)} label="Approved by" />}
			<label className={styles.check}>
				<input type="checkbox" checked={d.enabled} onChange={(e) => set('enabled', e.target.checked)} />
				<span>Active</span>
			</label>
			{error && <p className={styles.error}>{error}</p>}
			<div className={styles.actions}>
				<button type="submit" className={styles.primary} disabled={busy || (d.recurrence === 'weekly' && d.days.length === 0)}>
					{busy ? 'Saving…' : editing ? 'Save schedule' : 'Create schedule'}
				</button>
				<button type="button" className={styles.ghost} onClick={onCancel}>
					Cancel
				</button>
			</div>
		</form>
	);
}
