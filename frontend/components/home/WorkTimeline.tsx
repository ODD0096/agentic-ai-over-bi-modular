'use client';

/* A timeline of a person's open work by due date (kept as a component; not on Home at the moment): the previous
   month to the end of the next one on a fine dot axis, each open item with a due date a dot on its day (coloured by
   priority), today as a line, and a floating glass pill with what waits for them. Every dot is a work item row. */

import Link from 'next/link';
import { useSyncExternalStore } from 'react';
import h$ from './home.module.css';

export type TimelineItem = {
	id: string;
	title: string;
	due_at?: string | null;
	priority?: number | null;
	state?: string;
	legacy?: { open: string } | null;
};

const dotColour = (t: TimelineItem) =>
	t.priority === 1
		? '#e5484d'
		: t.priority === 2
			? '#f2a33a'
			: t.state === 'AWAITING_APPROVAL'
				? 'var(--ff-accent)'
				: 'var(--h-faint)';

const monthName = (d: Date) => d.toLocaleDateString('en-GB', { month: 'long', timeZone: 'UTC' });
const day = (iso: string) =>
	new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });

export function WorkTimeline({
	items,
	waiting,
	overdue,
	href = '/home?cockpit=1',
}: {
	items: TimelineItem[];
	/** how many items wait for the person's decision or review */
	waiting: number;
	overdue: number;
	/** where the pill and a dot without its own link open */
	href?: string;
}) {
	// the reader's own day, read after hydration (the server's clock and time zone differ from the reader's)
	const today = useSyncExternalStore(
		() => () => undefined,
		() => new Date().toISOString().slice(0, 10),
		() => '',
	);
	const now = today ? new Date(`${today}T00:00:00Z`) : null;
	const from = now ? new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() - 1, 1)) : null;
	const to = now ? new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + 2, 1)) : null;
	const pos = (d: Date) =>
		from && to ? ((d.getTime() - from.getTime()) / (to.getTime() - from.getTime())) * 100 : 0;
	const dots = items
		.filter((t) => t.due_at)
		.map((t, k) => ({ t, x: pos(new Date(t.due_at!)), k }))
		.filter((d) => d.x >= 1 && d.x <= 99);
	const months = from
		? [0, 1, 2].map((m) => {
				const a = new Date(Date.UTC(from.getUTCFullYear(), from.getUTCMonth() + m, 1));
				const b = new Date(Date.UTC(from.getUTCFullYear(), from.getUTCMonth() + m + 1, 1));
				return { name: monthName(a), x: (pos(a) + pos(b)) / 2, start: pos(a) };
			})
		: [];
	return (
		<div className={h$.timeline} aria-label="Open work by due date">
			{months.map((m) => (
				<span key={m.name}>
					{m.start > 0 ? <i className={h$.tick} style={{ left: `${m.start}%` }} /> : null}
					<span className={h$.month} style={{ left: `${m.x}%` }}>
						{m.name}
					</span>
				</span>
			))}
			{now ? <i className={h$.today} style={{ left: `${pos(now)}%` }} title="Today" /> : null}
			{dots.map((d) => (
				<Link
					key={d.t.id}
					href={
						d.t.legacy ? d.t.legacy.open : `/home?cockpit=${encodeURIComponent(d.t.id)}`
					}
					className={h$.dot}
					scroll={false}
					style={{
						left: `${d.x}%`,
						top: `${30 + (d.k % 3) * 14}%`,
						background: dotColour(d.t),
					}}
					title={`${d.t.title.split(' · ')[0]} · due ${day(d.t.due_at!)}`}
					aria-label={`${d.t.title.split(' · ')[0]}, due ${day(d.t.due_at!)}`}
				/>
			))}
			<Link href={href} className={h$.glass} scroll={false}>
				<b>
					<svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
						<path
							d="M2 11l4-4 3 3 5-6"
							fill="none"
							stroke="currentColor"
							strokeWidth="1.6"
							strokeLinecap="round"
							strokeLinejoin="round"
						/>
					</svg>
					{waiting} waiting for you
				</b>
				<span>
					{overdue} overdue · {dots.length} due in view
				</span>
			</Link>
		</div>
	);
}
