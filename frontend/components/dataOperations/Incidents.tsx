'use client';

/* Admin → Data operations → Incidents (owner, 20 Nov 2026: "a failed or late pipeline, a failed finance check or a
   changed certification opens an incident with an owner, severity and status"). The sweep opens one incident per
   occurrence of a signal (hourly, and when this tab opens); people assign an owner, acknowledge, resolve with what was
   done, or close as expected with why. Every action is an event in the incident's timeline. */

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { Dialog } from '@/components/fpa/ui';
import { DotOrText } from '@/components/home/DotNumber';
import { api } from '@/lib/predict/api';
import s from './dataOperations.module.css';
import { plainError } from '@/lib/failText';

type Event = { action: string; note: string | null; by: string; at: string };
type Incident = {
	incident_id: number;
	kind: string;
	subject: string;
	title: string;
	detail: string;
	severity: 'High' | 'Medium' | 'Low';
	status: 'open' | 'acknowledged' | 'resolved' | 'expected';
	owner: string | null;
	owner_name: string | null;
	opened_at: string;
	closed_at: string | null;
	signal_cleared_at: string | null;
	events: Event[];
};
type View = {
	incidents: Incident[];
	people: { id: string; name: string }[];
	/** closed (resolved or expected) in the last 30 days, counted by the API */
	closed_30d: number;
	opened?: number;
	cleared?: number;
	/** signal families the sweep could not read (their open incidents are left as they are) */
	errors?: string[];
};

const when = (iso: string) =>
	new Date(iso).toLocaleString('en-GB', {
		day: 'numeric',
		month: 'short',
		hour: '2-digit',
		minute: '2-digit',
	});
const STATUS: Record<Incident['status'], [string, string]> = {
	open: ['Open', 'bad'],
	acknowledged: ['Acknowledged', 'warn'],
	resolved: ['Resolved', 'ok'],
	expected: ['Expected', ''],
};
const RULE =
	'One incident per occurrence: a pipeline that fails or is blocked, until a run succeeds (High); a pipeline later than its cadence (Medium); failed finance checks, or figures changed after certification (High). Found every hour and when this tab opens; a resolved occurrence never opens again.';

export function Incidents() {
	const qc = useQueryClient();
	const [filter, setFilter] = useState<'active' | 'all'>('active');
	const [open, setOpen] = useState<Incident | null>(null);
	const [closing, setClosing] = useState<'resolve' | 'expected' | null>(null);
	const [note, setNote] = useState('');
	const [err, setErr] = useState<string | null>(null);
	const [swept, setSwept] = useState<{
		opened: number;
		cleared: number;
		errors: string[];
	} | null>(null);
	const q = useQuery({
		queryKey: ['dops-incidents'],
		queryFn: () => api<View>('/api/data-operations/incidents'),
	});
	// look for new signals when the tab opens (the worker also does it every hour)
	useEffect(() => {
		api<View>('/api/data-operations/incidents/sweep', { method: 'POST' })
			.then((v) => {
				qc.setQueryData(['dops-incidents'], v);
				setSwept({
					opened: v.opened ?? 0,
					cleared: v.cleared ?? 0,
					errors: v.errors ?? [],
				});
			})
			.catch((e: Error) => setErr(plainError(e)));
	}, [qc]);
	const v = q.data;
	const act = async (inc: Incident, action: string, body: { note?: string; owner?: string }) => {
		setErr(null);
		try {
			const next = await api<View>(
				`/api/data-operations/incidents/${inc.incident_id}/${action}`,
				{
					method: 'POST',
					body,
				},
			);
			qc.setQueryData(['dops-incidents'], next);
			setOpen(next.incidents.find((x) => x.incident_id === inc.incident_id) ?? null);
			setClosing(null);
			setNote('');
		} catch (e) {
			setErr((e as Error).message);
		}
	};
	if (q.isError) return <p className={s.msgBad}>{(q.error as Error).message}</p>;
	if (!v) return <p className={s.empty}>Reading the incidents…</p>;
	const active = v.incidents.filter((x) => x.status === 'open' || x.status === 'acknowledged');
	const shown = filter === 'active' ? active : v.incidents;
	const closed30 = v.closed_30d;
	return (
		<>
			<section className={s.kpis} aria-label="Incidents in figures">
				{(
					[
						[
							'Open',
							v.incidents.filter((x) => x.status === 'open').length,
							'nobody has taken them yet',
						],
						[
							'Acknowledged',
							v.incidents.filter((x) => x.status === 'acknowledged').length,
							'someone is on it',
						],
						[
							'High severity',
							active.filter((x) => x.severity === 'High').length,
							'of the active incidents',
						],
						['Closed', closed30, 'resolved or expected, last 30 days'],
					] as const
				).map(([l, val, sub]) => (
					<div key={l} className={s.kpi}>
						<span className={s.kpiLabel}>{l}</span>
						<span className={s.kpiValue}>
							<DotOrText value={val} size={26} />
						</span>
						<span className={s.kpiSub}>{sub}</span>
					</div>
				))}
			</section>
			<section className={s.card}>
				<div className={s.cardHead}>
					<h2 className={s.cardTitle}>Incidents</h2>
					<div className={s.filters} role="group" aria-label="Which incidents">
						{(
							[
								['active', 'Active'],
								['all', 'All'],
							] as const
						).map(([k, l]) => (
							<button
								key={k}
								type="button"
								aria-pressed={filter === k}
								className={`${s.pill} ${filter === k ? s.pillOn : ''}`}
								onClick={() => setFilter(k)}
							>
								{l}
							</button>
						))}
					</div>
				</div>
				<p className={s.cardSub}>
					{RULE}
					{swept
						? ` Just checked: ${swept.opened} new, ${swept.cleared} signals cleared.`
						: ''}
				</p>
				{err && <p className={s.msgBad}>{err}</p>}
				{swept?.errors.map((e) => (
					<p key={e} className={s.msgBad}>
						{e}
					</p>
				))}
				{shown.length ? (
					<div className={s.list} style={{ maxHeight: 'none' }}>
						{shown.map((x) => (
							<button
								key={x.incident_id}
								type="button"
								className={`${s.row} ${s.pickRow}`}
								onClick={() => setOpen(x)}
							>
								<span
									className={`${s.chip} ${x.severity === 'High' ? s.bad : s.warn}`}
								>
									{x.severity}
								</span>
								<span className={s.rowMain}>
									<span className={s.rowTitle}>{x.title}</span>
									<span className={s.rowSub}>
										{x.kind} · opened {when(x.opened_at)} ·{' '}
										{x.owner_name ?? 'no owner yet'}
										{x.signal_cleared_at ? ' · signal cleared' : ''}
									</span>
								</span>
								<span
									className={`${s.chip} ${STATUS[x.status][1] ? s[STATUS[x.status][1]] : ''}`}
								>
									{STATUS[x.status][0]}
								</span>
							</button>
						))}
					</div>
				) : (
					<p className={s.empty}>
						{filter === 'active'
							? 'No active incident: every pipeline ran as expected, and no finance check failed or certified month changed.'
							: 'No incident has been opened yet.'}
					</p>
				)}
			</section>
			{open && (
				<Dialog
					side
					title={open.title}
					sub={`${open.severity} · ${STATUS[open.status][0]} · ${open.kind} · ${open.subject}`}
					onClose={() => {
						setOpen(null);
						setClosing(null);
					}}
				>
					<div className={s.detail}>
						<p className={s.p}>{open.detail}</p>
						<div className={s.form}>
							<label className={s.field}>
								Owner
								<select
									className={s.select}
									value={open.owner ?? ''}
									disabled={
										open.status === 'resolved' || open.status === 'expected'
									}
									onChange={(e) =>
										e.target.value &&
										act(open, 'assign', { owner: e.target.value })
									}
								>
									<option value="">No owner yet</option>
									{v.people.map((p) => (
										<option key={p.id} value={p.id}>
											{p.name}
										</option>
									))}
								</select>
							</label>
						</div>
						{(open.status === 'open' || open.status === 'acknowledged') && (
							<div className={s.actions}>
								{open.status === 'open' && (
									<button
										type="button"
										className={s.secondary}
										onClick={() => act(open, 'acknowledge', {})}
									>
										Acknowledge
									</button>
								)}
								<button
									type="button"
									className={s.primary}
									onClick={() => setClosing('resolve')}
								>
									Resolve
								</button>
								<button
									type="button"
									className={s.secondary}
									onClick={() => setClosing('expected')}
								>
									Close as expected
								</button>
							</div>
						)}
						{closing && (
							<div className={s.detail}>
								<label className={s.field}>
									{closing === 'resolve' ? 'What was done' : 'Why it is expected'}
									<input
										value={note}
										onChange={(e) => setNote(e.target.value)}
										placeholder={
											closing === 'resolve'
												? 'e.g. fixed the source key and ran the pipeline again'
												: 'e.g. planned ERP maintenance this weekend'
										}
									/>
								</label>
								<div className={s.actions}>
									<button
										type="button"
										className={s.primary}
										disabled={note.trim().length < 8}
										onClick={() => act(open, closing, { note })}
									>
										{closing === 'resolve' ? 'Resolve' : 'Close as expected'}
									</button>
								</div>
							</div>
						)}
						{err && <p className={s.msgBad}>{err}</p>}
						<h3 className={s.cardTitle}>Timeline</h3>
						<div className={s.list} style={{ maxHeight: 'none' }}>
							{open.events.map((e, i) => (
								<div key={i} className={s.row}>
									<span className={s.rowMain}>
										<span className={s.rowTitle}>
											{e.action.charAt(0).toUpperCase() + e.action.slice(1)}
										</span>
										<span className={s.rowSub}>
											{e.by} · {when(e.at)}
											{e.note
												? ` · ${e.action === 'assigned' ? (v.people.find((p) => p.id === e.note)?.name ?? e.note) : `“${e.note}”`}`
												: ''}
										</span>
									</span>
								</div>
							))}
						</div>
					</div>
				</Dialog>
			)}
		</>
	);
}
