// SPDX-FileCopyrightText: Copyright (c) 2025-2026, NVIDIA CORPORATION & AFFILIATES. All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { FC } from 'react';
import type { ChartKpi } from './types';
import { deltaColor, isChange } from '@/lib/deltaTone';

/** Headline KPI tiles, shared by the full chart (above the plot) and the standalone card. */
export const KpiTiles: FC<{ kpis: (ChartKpi & { color?: string })[] }> = ({ kpis }) =>
	kpis.length === 0 ? null : (
		<div className="result-chart-kpis">
			{kpis.map((kpi, i) => (
				<div key={i} className={`result-chart-kpi tone-${kpi.tone ?? 'default'}`}>
					<span className="result-chart-kpi-k">{kpi.label}</span>
					<span className="result-chart-kpi-v" style={kpi.color ? { color: kpi.color } : undefined}>
						{kpi.value}
					</span>
					{kpi.sub && <span className="result-chart-kpi-s">{kpi.sub}</span>}
				</div>
			))}
		</div>
	);

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const readableDates = (t: string) => t.replace(/(\d{4})[-_ ](\d{2})[-_ ](\d{2})/g, (_, y, mo, d) => `${Number(d)} ${MONTHS[Number(mo) - 1]} ${y}`);
const human = (c: string) =>
	c.includes('_') || c === c.toUpperCase() ? c.toLowerCase().replace(/_/g, ' ').replace(/\b(ecl|ead|pd|lgd)\b/g, (w) => w.toUpperCase()) : c;

/** A KPI value as people read it: $19.53M for an amount, 9.3% for a share, 1,234 for a count. */
function readable(label: string, value: string): string {
	const n = Number(String(value).replace(/[,$\s]/g, ''));
	if (!Number.isFinite(n) || /[a-z%]/i.test(String(value).replace(/e[+-]?\d+$/i, ''))) return String(value);
	if (/share|ratio|rate|pct|percent|coverage/i.test(label)) return `${(Math.abs(n) <= 1 ? n * 100 : n).toFixed(1)}%`;
	if (/ecl|exposure|ead|balance|outstanding|amount|movement|value|limit/i.test(label) && !/count|accounts|number/i.test(label)) {
		const a = Math.abs(n);
		const s = a >= 1e9 ? `${(a / 1e9).toFixed(2)}B` : a >= 1e6 ? `${(a / 1e6).toFixed(2)}M` : a >= 1e3 ? `${(a / 1e3).toFixed(1)}K` : a.toFixed(0);
		return `${n < 0 ? '−' : isChange(label) && n > 0 ? '+' : ''}$${s}`;
	}
	return `${isChange(label) && n > 0 ? '+' : ''}${n.toLocaleString('en-US', { maximumFractionDigits: 2 })}`;
}

/** A difference reads in colour: green, red or black by what it means (lib/deltaTone.ts). */
function toneOf(label: string, value: string, title?: string): string | undefined {
	if (!isChange(label) && !isChange(title)) return undefined;
	const n = Number(String(value).replace(/[,$\s]/g, ''));
	return Number.isFinite(n) ? deltaColor(n, `${label} ${title ?? ''}`) : undefined;
}

/**
 * A KPI-only result (a single value or a one-entity result). One figure reads best as a sentence
 * with the figure in it; a few figures as tiles, each formatted as people read it.
 */
export const ChartKpiCard: FC<{ kpis: ChartKpi[]; title?: string; subtitle?: string }> = ({
	kpis,
	title,
	subtitle,
}) =>
	kpis.length === 1 ? (
		<div className="ff-sentence" aria-label={title ?? 'Result'}>
			<p>
				{readableDates(title || human(kpis[0].label))} <span className="ff-sentence-is">is</span>{' '}
				<b title={String(kpis[0].value)} style={{ color: toneOf(kpis[0].label, String(kpis[0].value), title) }}>
					{readable(isChange(title) ? `${kpis[0].label} change` : kpis[0].label, String(kpis[0].value))}
				</b>
				{subtitle ? <span className="ff-sentence-ctx"> ({readableDates(subtitle)})</span> : null}.
			</p>
		</div>
	) : (
		<figure className="result-chart result-chart--kpi-only" aria-label={title ?? 'Result'}>
			<KpiTiles
				kpis={kpis.map((k) => ({
					...k,
					label: readableDates(human(k.label)),
					value: readable(k.label, String(k.value)),
					color: toneOf(k.label, String(k.value)),
				}))}
			/>
			{title && (
				<figcaption className="result-chart-head">
					<span className="result-chart-title">{readableDates(title)}</span>
					{subtitle && <span className="result-chart-sub">{readableDates(subtitle)}</span>}
				</figcaption>
			)}
		</figure>
	);
