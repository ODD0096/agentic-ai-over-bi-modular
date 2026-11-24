'use client';

/* Create or edit a trigger (AUT-02): one headline figure of one of the organisation's dashboards, for a period and
   filters, above or below a threshold or moving more than a percentage against the previous period, checked at a
   frequency. The figures and their units come from the dashboard's own KPI rows (/automations/catalog). */

import { useMemo, useState } from 'react';
import { FilterPickers, PeoplePicker, PeriodPicker, api } from './shared';
import type { Catalog, Condition, Overview, Trigger } from './types';
import styles from './automation.module.css';

type Draft = Pick<
	Trigger,
	'name' | 'condition' | 'period' | 'filters' | 'frequency' | 'action' | 'recipients' | 'approvers' | 'requires_approval' | 'enabled'
> & { dashboard_id: string; kpi: string };

const CONDITION_LABEL: Record<Condition, string> = {
	above: 'Is above',
	below: 'Is below',
	rise: 'Rises more than',
	fall: 'Falls more than',
	move: 'Moves more than (either way)',
};

const SCALE: Record<string, number> = { k: 1e3, m: 1e6, b: 1e9 };

/** "190M", "1.2b", "2,500" -> a number; null when it is not one. */
function parseAmount(text: string): number | null {
	const m = text
		.trim()
		.replace(/[\s,$]/g, '')
		.match(/^(-?\d+(?:\.\d+)?)([kmb])?$/i);
	if (!m) return null;
	return Number(m[1]) * (m[2] ? SCALE[m[2].toLowerCase()] : 1);
}

const isChange = (c: Condition) => c === 'rise' || c === 'fall' || c === 'move';

export function TriggerForm({
	data,
	catalog,
	editing,
	onDone,
	onCancel,
}: {
	data: Overview;
	catalog: Catalog;
	editing: Trigger | null;
	onDone: (msg: string) => void;
	onCancel: () => void;
}) {
	const first = catalog.kpis[0];
	const [d, setD] = useState<Draft>(() => ({
		name: editing?.name ?? 'Headline figure alert',
		dashboard_id: editing?.dashboard_id ?? first?.dashboard_id ?? '',
		kpi: editing?.kpi ?? first?.label ?? '',
		condition: editing?.condition ?? 'above',
		period: editing?.period ?? catalog.default_period,
		filters: editing?.filters ?? {},
		frequency: editing?.frequency ?? 'daily',
		action: editing?.action ?? 'alert',
		recipients: editing?.recipients ?? [],
		approvers: editing?.approvers ?? [data.me.id],
		requires_approval: editing?.requires_approval ?? true,
		enabled: editing?.enabled ?? true,
	}));
	const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((cur) => ({ ...cur, [k]: v }));
	const kpi = useMemo(() => catalog.kpis.find((k) => k.dashboard_id === d.dashboard_id && k.label === d.kpi), [catalog, d.dashboard_id, d.kpi]);
	const rate = kpi?.rate ?? editing?.kpi_format?.startsWith('pct') ?? false;
	// the threshold as typed: a rate in %, a change in % (pp for a rate), anything else in the figure's own unit
	const [typed, setTyped] = useState<string>(() => {
		if (!editing) return '';
		const t = Number(editing.threshold);
		return !isChange(editing.condition) && editing.kpi_format?.startsWith('pct') ? String(Math.round(t * 1e6) / 1e4) : String(t);
	});
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const dashboards = catalog.dashboards.filter((x) => catalog.kpis.some((k) => k.dashboard_id === x.id));
	const unit = isChange(d.condition) ? (rate ? 'percentage points' : '%') : rate ? '%' : kpi?.unit || 'the figure’s own unit';

	const save = async () => {
		const n = parseAmount(typed);
		if (n === null) {
			setError('Enter a threshold, e.g. 5, 2.5 or 190M');
			return;
		}
		if (isChange(d.condition) && n < 0) {
			setError('Give the change as a positive number');
			return;
		}
		const threshold = !isChange(d.condition) && rate ? n / 100 : n;
		setBusy(true);
		setError(null);
		try {
			const body = { ...d, threshold };
			if (editing) await api(`triggers/${editing.id}`, 'PUT', body);
			else await api('triggers', 'POST', body);
			onDone(editing ? 'Trigger saved; it is checked again now.' : 'Trigger created; it is checked now.');
		} catch (e) {
			setError(e instanceof Error ? e.message : 'The trigger was not saved');
		} finally {
			setBusy(false);
		}
	};

	if (!catalog.kpis.length) return <p className={styles.muted}>Your dashboards have no headline figures to watch yet.</p>;

	return (
		<form
			className={styles.form}
			onSubmit={(e) => {
				e.preventDefault();
				void save();
			}}
		>
			<h3 className={styles.h3}>{editing ? 'Edit trigger' : 'New trigger'}</h3>
			<div className={styles.formGrid}>
				<label>
					<span>Name</span>
					<input value={d.name} maxLength={80} required onChange={(e) => set('name', e.target.value)} />
				</label>
				<label>
					<span>Dashboard</span>
					<select
						value={d.dashboard_id}
						onChange={(e) => {
							const id = e.target.value;
							setD((cur) => ({ ...cur, dashboard_id: id, kpi: catalog.kpis.find((k) => k.dashboard_id === id)?.label ?? '' }));
							setTyped('');
						}}
					>
						{dashboards.map((x) => (
							<option key={x.id} value={x.id}>
								{x.title}
							</option>
						))}
					</select>
				</label>
				<label>
					<span>Figure</span>
					<select
						value={d.kpi}
						onChange={(e) => {
							set('kpi', e.target.value);
							setTyped('');
						}}
					>
						{catalog.kpis
							.filter((k) => k.dashboard_id === d.dashboard_id)
							.map((k) => (
								<option key={k.label} value={k.label}>
									{k.label}
								</option>
							))}
					</select>
					{kpi && (
						<small>
							Now {kpi.value_text}
							{kpi.prev_text ? ` (${kpi.prev_text}${kpi.change_text ? `, ${kpi.change_text}` : ''})` : ''} for{' '}
							{catalog.periods.find((p) => p.value === catalog.default_period)?.label ?? 'the default period'}, without filters.
						</small>
					)}
				</label>
				<label>
					<span>Fires when it</span>
					<select
						value={d.condition}
						onChange={(e) => {
							set('condition', e.target.value as Condition);
							setTyped('');
						}}
					>
						{(Object.keys(CONDITION_LABEL) as Condition[]).map((c) => (
							<option key={c} value={c}>
								{CONDITION_LABEL[c]}
							</option>
						))}
					</select>
				</label>
				<label>
					<span>Threshold ({unit})</span>
					<input inputMode="decimal" value={typed} required placeholder={isChange(d.condition) ? 'e.g. 5' : rate ? 'e.g. 12.5' : 'e.g. 190M'} onChange={(e) => setTyped(e.target.value)} />
					{isChange(d.condition) && <small>Compared with the {catalog.period_basis === 'snapshot' ? 'start of the period' : 'previous period'}.</small>}
				</label>
				<PeriodPicker catalog={catalog} value={d.period} onChange={(v) => set('period', v)} label="Period" />
				<FilterPickers catalog={catalog} value={d.filters} onChange={(v) => set('filters', v)} />
				<label>
					<span>Check</span>
					<select value={d.frequency} onChange={(e) => set('frequency', e.target.value as Draft['frequency'])}>
						<option value="hourly">Every hour</option>
						<option value="daily">Every day</option>
						<option value="weekly">Every week</option>
					</select>
					<small>New data shows as soon as it is loaded.</small>
				</label>
				<label>
					<span>When it fires</span>
					<select value={d.action} onChange={(e) => set('action', e.target.value as Draft['action'])}>
						<option value="alert">Send an alert</option>
						<option value="alert_report">Send an alert and prepare a report of this dashboard</option>
					</select>
				</label>
			</div>
			<p className={styles.muted}>It fires once when the condition is met, and again only after it no longer held.</p>
			<PeoplePicker people={data.people} value={d.recipients} onChange={(v) => set('recipients', v)} label="Alert goes to" />
			{d.action === 'alert_report' && (
				<>
					<label className={styles.check}>
						<input type="checkbox" checked={d.requires_approval} onChange={(e) => set('requires_approval', e.target.checked)} />
						<span>Approve the report before it is delivered</span>
					</label>
					{d.requires_approval && <PeoplePicker people={data.people} value={d.approvers} onChange={(v) => set('approvers', v)} label="Approved by" />}
				</>
			)}
			<label className={styles.check}>
				<input type="checkbox" checked={d.enabled} onChange={(e) => set('enabled', e.target.checked)} />
				<span>Active</span>
			</label>
			{error && <p className={styles.error}>{error}</p>}
			<div className={styles.actions}>
				<button type="submit" className={styles.primary} disabled={busy}>
					{busy ? 'Saving…' : editing ? 'Save trigger' : 'Create trigger'}
				</button>
				<button type="button" className={styles.ghost} onClick={onCancel}>
					Cancel
				</button>
			</div>
		</form>
	);
}
