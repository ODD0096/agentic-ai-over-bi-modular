'use client';

/* An approved forecast as a widget of the AI Cockpit's Prioritization column (owner, 13 Nov 2026: "the forecasts
   that are approved must be widgets"). The card shows the next month of the latest approved run with its 80% band,
   the unit and the date it is as of — every figure a row of `approved_forecasts`, sent by the Home overview
   (`prioritization_forecasts`). ↗ opens the shared centered pop-up with the full chart: the same forecast as a
   registry widget (`FCST-…`, `/api/widgets/preview`), so nothing is drawn from a second source. */

import { useEffect, useState } from 'react';
import { InsightModal } from '@/components/insight/InsightModal';
import { DotOrText } from '@/components/home/DotNumber';
import h$ from '@/components/home/home.module.css';
import { fmt, fmtDate, monthYear } from '@/components/packs/charts';
import { sendJson } from '@/components/packs/tiles';
import { WidgetRenderer } from '@/components/widgets/WidgetRenderer';
import type { WidgetResult } from '@/types/widgets';
import { Info } from './InsightCards';
import type { ForecastCard } from './types';
import w from './work.module.css';

const num = (v: number | null | undefined) =>
	typeof v === 'number' ? fmt(v, Math.abs(v) >= 100 ? 'number' : 'number2') : '—';
const band = (p: ForecastCard['next']) =>
	p.lo80 === null || p.hi80 === null ? null : `${num(p.lo80)} – ${num(p.hi80)}`;

/** The full forecast (path, 80% band, latest actuals) as the registry widget draws it. */
function FullChart({ c }: { c: ForecastCard }) {
	const [res, setRes] = useState<WidgetResult | null>(null);
	const [failed, setFailed] = useState(false);
	useEffect(() => {
		if (!c.widget_id) return;
		let live = true;
		sendJson<WidgetResult>('/api/widgets/preview', 'POST', {
			logical_id: c.widget_id,
			config: { view: 'forecast_path' },
		})
			.then((r) => live && setRes(r))
			.catch(() => live && setFailed(true));
		return () => {
			live = false;
		};
	}, [c.widget_id]);
	if (!c.widget_id || failed)
		return <p className={h$.muted}>The full chart is on the forecast&apos;s own page.</p>;
	if (!res) return <div className={h$.muted}>Reading the forecast…</div>;
	return <WidgetRenderer result={res} mode="expanded" />;
}

export function ForecastCockpitCard({ c }: { c: ForecastCard }) {
	const [open, setOpen] = useState(false);
	const u = c.unit ? ` ${c.unit}` : '';
	const nb = band(c.next);
	const lb = band(c.last);
	const basis = `Approved by ${c.approved_by ?? 'the approver'}, model ${c.version}, as of ${fmtDate(c.as_of)}; run ${c.run_id} of the approved forecasts.`;
	return (
		<div className={h$.card}>
			<div className={h$.cardHead}>
				<span className={h$.cardTitle} data-no-translate>
					{c.name}
				</span>
				<button
					type="button"
					className={h$.roundBtn}
					aria-label={`Open the forecast of ${c.name}`}
					onClick={() => setOpen(true)}
				>
					↗
				</button>
			</div>
			<span className={w.kpiEyebrow}>
				Expected, {monthYear(c.next.date)}
				<Info label="Where this figure comes from" text={basis} />
			</span>
			<span data-no-translate>
				<DotOrText value={num(c.next.value)} size={34} className={h$.dots} />
				{c.unit ? <span className={w.small}>{u}</span> : null}
			</span>
			<span className={w.small} data-no-translate>
				{nb ? `80% band ${nb}${u}` : 'No interval for this model'} · as of{' '}
				{fmtDate(c.as_of)}
			</span>
			{open ? (
				<InsightModal
					eyebrow="Approved forecast"
					title={c.name}
					headline={`${num(c.next.value)}${u} expected for ${monthYear(c.next.date)}${nb ? `, within ${nb}${u} (80% band)` : ''}.`}
					visual={<FullChart c={c} />}
					figures={[
						{
							label: `Expected, ${monthYear(c.next.date)}`,
							value: `${num(c.next.value)}${u}`,
						},
						...(nb ? [{ label: '80% band', value: `${nb}${u}` }] : []),
						...(c.months > 1
							? [
									{
										label: `Expected, ${monthYear(c.last.date)}`,
										value: `${num(c.last.value)}${u}`,
									},
								]
							: []),
						{ label: 'As of', value: fmtDate(c.as_of) },
					]}
					insights={[
						{
							title: 'Approved',
							tag: 'Approved forecast',
							tone: 'ok',
							text: `Approved by ${c.approved_by ?? 'the approver'}; model ${c.version}; data as of ${fmtDate(c.as_of)}.`,
						},
						{
							title: `Next month, ${monthYear(c.next.date)}`,
							text: `${num(c.next.value)}${u} expected${nb ? `; 80% of outcomes the model expects fall within ${nb}${u}` : ''}.`,
						},
						...(c.months > 1
							? [
									{
										title: `End of the run, ${monthYear(c.last.date)}`,
										text: `${num(c.last.value)}${u} expected${lb ? `, within ${lb}${u}` : ''}; ${c.months} months forecast in all.`,
									},
								]
							: []),
					]}
					buttons={[
						{ label: 'Open the forecast', href: `/forecasts?p=${c.spec_id}` },
						{
							label: 'Ask in chat',
							href: `/chat?ask=${encodeURIComponent(`What drives the approved forecast of ${c.name}?`)}`,
						},
					]}
					onClose={() => setOpen(false)}
				/>
			) : null}
		</div>
	);
}
