'use client';

/* Small helpers shared by the Automation Center screens. */

import type { Catalog, Filters, Person, Schedule, TaskStatus } from './types';
import styles from './automation.module.css';
import { failText } from '@/lib/failText';

export async function api<T = unknown>(path: string, method = 'GET', body?: unknown): Promise<T> {
	const res = await fetch(`/api/automations/${path}`, {
		method,
		headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
		body: body === undefined ? undefined : JSON.stringify(body),
		cache: 'no-store',
	});
	if (!res.ok) {
		const d = (await res.json().catch(() => ({}))) as { detail?: unknown };
		const detail = Array.isArray(d.detail)
			? d.detail.map((x: { msg?: string }) => x.msg ?? '').join('; ')
			: typeof d.detail === 'string'
				? d.detail
				: '';
		throw new Error(detail || failText(res.status));
	}
	return res.json() as Promise<T>;
}

/** A moment in the reader's own time zone: "Mon 9 Nov 2026, 08:00". */
export function fmtWhen(iso: string | null | undefined): string {
	if (!iso) return '—';
	const d = new Date(iso);
	if (Number.isNaN(d.getTime())) return '—';
	return new Intl.DateTimeFormat('en-GB', {
		weekday: 'short',
		day: 'numeric',
		month: 'short',
		year: 'numeric',
		hour: '2-digit',
		minute: '2-digit',
		hour12: false,
	}).format(d);
}

export const fmtDay = (iso: string | null | undefined) =>
	iso
		? new Intl.DateTimeFormat('en-GB', {
				day: 'numeric',
				month: 'short',
				year: 'numeric',
				timeZone: 'UTC',
			}).format(new Date(iso))
		: '—';

export const userZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone;

export const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

export const TIMEZONES = [
	'Asia/Dubai',
	'Asia/Riyadh',
	'Asia/Qatar',
	'Asia/Kuwait',
	'Asia/Bahrain',
	'Asia/Muscat',
	'Asia/Amman',
	'Africa/Cairo',
	'Africa/Casablanca',
	'Europe/London',
	'Europe/Amsterdam',
	'UTC',
];

export function recurrenceText(
	s: Pick<Schedule, 'recurrence' | 'days' | 'month_day' | 'at_time' | 'tz'>,
): string {
	const at = `${s.at_time} (${s.tz})`;
	if (s.recurrence === 'daily') return `Every day at ${at}`;
	if (s.recurrence === 'monthly') return `Monthly on day ${s.month_day} at ${at}`;
	const days = s.days.length === 7 ? 'every day' : s.days.map((d) => DAYS[d]).join(', ');
	return `Weekly on ${days} at ${at}`;
}

export const STATUS_LABEL: Record<TaskStatus, string> = {
	queued: 'Queued',
	running: 'Running',
	awaiting_approval: 'Awaiting approval',
	approved: 'Approved',
	delivered: 'Delivered',
	rejected: 'Rejected',
	changes_requested: 'Changes requested',
	failed: 'Failed',
};

export const nameOf = (people: Person[], id: string | null | undefined) => {
	if (!id) return '—';
	if (id === 'automation') return 'Automation';
	const p = people.find((x) => x.id === id);
	return p ? p.name || p.email : 'A former user';
};

/** Pick colleagues (recipients, approvers) from the app's users. */
export function PeoplePicker({
	people,
	value,
	onChange,
	label,
}: {
	people: Person[];
	value: string[];
	onChange: (v: string[]) => void;
	label: string;
}) {
	return (
		<fieldset className={styles.people}>
			<legend>{label}</legend>
			{people.length === 0 ? (
				<span className={styles.muted}>No colleagues found.</span>
			) : (
				people.map((p) => {
					const on = value.includes(p.id);
					return (
						<label key={p.id} className={on ? styles.chipOn : styles.chip}>
							<input
								type="checkbox"
								checked={on}
								onChange={(e) =>
									onChange(
										e.target.checked
											? [...value, p.id]
											: value.filter((x) => x !== p.id),
									)
								}
							/>
							<span data-no-translate>{p.name || p.email}</span>
						</label>
					);
				})
			)}
		</fieldset>
	);
}

/** One picker per filter of the organisation's dashboards (whatever its filters are). */
export function FilterPickers({
	catalog,
	value,
	onChange,
}: {
	catalog: Catalog;
	value: Filters;
	onChange: (v: Filters) => void;
}) {
	return (
		<>
			{catalog.filters.map((f) => (
				<label key={f.id}>
					<span>{f.label}</span>
					<select
						value={value[f.id] ?? 'all'}
						onChange={(e) => onChange({ ...value, [f.id]: e.target.value })}
					>
						<option value="all">{f.all_label}</option>
						{f.options.map((o) => (
							<option key={o.value} value={o.value}>
								{o.label}
							</option>
						))}
					</select>
				</label>
			))}
		</>
	);
}

/** The organisation's periods, with the pack's own labels. */
export function PeriodPicker({
	catalog,
	value,
	onChange,
	label,
}: {
	catalog: Catalog;
	value: string;
	onChange: (v: string) => void;
	label: string;
}) {
	return (
		<label>
			<span>{label}</span>
			<select value={value} onChange={(e) => onChange(e.target.value)}>
				{catalog.periods.map((p) => (
					<option key={p.value} value={p.value}>
						{p.label}
					</option>
				))}
			</select>
		</label>
	);
}
