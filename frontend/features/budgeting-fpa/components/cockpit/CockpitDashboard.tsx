// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

/* The FP&A cockpit page (owner decision, 17 Nov 2026; modules/fpa_cockpit/README.md "Layout"): the dashboards of a
   module with `layout: cockpit` are drawn here instead of the generic PackDashboard. The toggle bar, the title and its
   purpose, the filter chips (Entity, Region, Period, Forecast, Export), the KPI strip and the cards; a card opens the
   widget pop-up. The data is the same API as every dashboard (/api/packs/dashboards/<id>). */

import { useCallback, useEffect, useState } from 'react';
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { setMoneySymbol } from '@/components/packs/charts';
import { DashboardSwitcher, type SwitcherItem } from '@/components/packs/DashboardSwitcher';
import { ExportMenu } from '@/components/packs/ExportMenu';
import type { Catalog } from '@/components/packs/tiles';
import { BoardView } from './boards';
import { monthLabel, type CockpitDash } from './kit';
import { dashboardQuery, usePrefetchLikelyNext } from '@/components/packs/prefetch';
import { Popup, prefetchStoredInsights, type PopupSpec } from './Popup';
import c from '@/components/fpaCockpit/cockpit.module.css';

export function CockpitChips({
	catalog,
	values,
	period,
	forecast,
	asof,
	onSet,
	exportFor,
}: {
	catalog: Catalog;
	values: Record<string, string>;
	period: string;
	forecast?: string;
	asof: string;
	onSet: (k: string, v: string) => void;
	exportFor?: {
		id?: string;
		period: string;
		filters: string;
		dashboards: { id: string; title: string }[];
	};
}) {
	return (
		<div className={c.chips}>
			{catalog.filters.map((f) => (
				<label key={f.id} className={`${c.chip} ${c.chipTint}`}>
					<span aria-hidden>⛉</span>
					{f.label}
					<select
						value={values[f.id] ?? 'all'}
						onChange={(e) => onSet(f.id, e.target.value)}
						aria-label={f.label}
					>
						<option value="all">{f.all_label}</option>
						{f.options.map((o) => (
							<option key={o.value} value={o.value}>
								{o.label}
							</option>
						))}
					</select>
					<span className={c.chipCaret}>▾</span>
				</label>
			))}
			<label className={c.chip}>
				Period
				<select
					value={period}
					onChange={(e) => onSet('period', e.target.value)}
					aria-label="Period"
				>
					{catalog.periods.map((p) => (
						<option key={p.value} value={p.value}>
							{monthLabel(asof)} · {p.label}
						</option>
					))}
				</select>
				<span className={c.chipCaret}>▾</span>
			</label>
			<span className={c.chip} title="The latest estimate in force for the year">
				Forecast <b>{forecast ?? '—'}</b>
			</span>
			{exportFor && (
				<span className={c.exportWrap}>
					<ExportMenu
						dashboardId={exportFor.id}
						dashboards={exportFor.dashboards}
						period={exportFor.period}
						filters={exportFor.filters}
					/>
				</span>
			)}
		</div>
	);
}

export function CockpitDashboard({ dashId, catalog }: { dashId: string; catalog: Catalog }) {
	const router = useRouter();
	const pathname = usePathname();
	const params = useSearchParams();
	const values: Record<string, string> = Object.fromEntries(
		catalog.filters.map((f) => [f.id, params.get(f.id) ?? 'all']),
	);
	const filters = new URLSearchParams(values).toString();
	const period = params.get('period') ?? catalog.default_period;
	const [popup, setPopup] = useState<PopupSpec | null>(null);
	const qs = new URLSearchParams({ period, ...values }).toString();
	// kept per dashboard, period and filters, so coming back is instant and a change keeps the last figures, dimmed
	const dashQuery = useQuery({
		...dashboardQuery<CockpitDash>(dashId, period, values),
		placeholderData: keepPreviousData,
	});
	const dash = dashQuery.data ?? null;
	const error = dashQuery.error?.message ?? null;
	const qc = useQueryClient();
	usePrefetchLikelyNext({
		ready: Boolean(dash) && !dashQuery.isPlaceholderData,
		dashId,
		period,
		filterValues: values,
		periods: catalog.periods.map((p) => p.value),
		dashboardIds: catalog.dashboards.map((d) => d.id),
	});
	const prefetchQs = dashQuery.isPlaceholderData || !dash ? null : qs;
	// once the figures are on screen, the cards' stored analyses are read while the browser is idle
	useEffect(() => {
		if (!dash || prefetchQs === null) return;
		const ids = [...new Set(dash.tiles.map((t) => t.id))].slice(0, 12);
		const run = () => prefetchStoredInsights(qc, dashId, ids, prefetchQs);
		const idle = window.requestIdleCallback?.(run) ?? window.setTimeout(run, 300);
		return () => (window.cancelIdleCallback ?? window.clearTimeout)(idle);
	}, [qc, dash, dashId, prefetchQs]);

	const setParam = useCallback(
		(k: string, v: string) => {
			const q = new URLSearchParams(params.toString());
			q.set(k, v);
			router.replace(`${pathname}?${q}`, { scroll: false });
		},
		[params, pathname, router],
	);
	setMoneySymbol(catalog.currency?.symbol);
	const items: SwitcherItem[] = [
		{
			key: 'all',
			href: `/dashboards?${qs}`,
			title: 'All dashboards',
			kind: 'curated' as const,
		},
		...catalog.dashboards.map((d) => ({
			key: `pack:${d.id}`,
			href: `/dashboards/${d.id}?${qs}`,
			title: d.title,
			kind: 'curated' as const,
		})),
	];
	const current = catalog.dashboards.find((d) => d.id === dashId);
	const shown = dash && dash.id === dashId ? dash : null;
	const scopeLabel = catalog.filters
		.map((f) =>
			values[f.id] === 'all'
				? f.all_label.toLowerCase()
				: (f.options.find((o) => o.value === values[f.id])?.label ?? values[f.id]),
		)
		.join(' · ');
	const scope = shown
		? `${scopeLabel} · ${monthLabel(shown.windows.cur_end ?? catalog.asof)} ${shown.period_label}`
		: scopeLabel;
	const loading = dashQuery.isPlaceholderData && !error;

	return (
		<div className={`${c.root} ff-accent-pink`}>
			<div className={c.inner}>
				<DashboardSwitcher items={items} current={`pack:${dashId}`} />
				<div className={c.head}>
					<div className={c.titleBlock}>
						<h1 className={c.h1}>{current?.title ?? shown?.title ?? 'Dashboard'}</h1>
						<p className={c.purpose}>
							{shown?.subtitle ??
								(current as { subtitle?: string } | undefined)?.subtitle ??
								''}
						</p>
					</div>
					<CockpitChips
						catalog={catalog}
						values={values}
						period={period}
						asof={shown?.windows.cur_end ?? catalog.asof}
						forecast={shown?.badges?.find((b) => b.label === 'Forecast')?.value}
						onSet={setParam}
						exportFor={{
							id: dashId,
							period,
							filters,
							dashboards: items.map((x) => ({
								id: x.key.replace(/^pack:/, ''),
								title: x.title,
							})),
						}}
					/>
				</div>
				{error && <p className={c.error}>{error}</p>}
				{!shown && !error && (
					<div className={c.grid}>
						{[0, 1, 2, 3, 4, 5, 6, 7].map((i) => (
							<div key={i} className={c.skeleton} />
						))}
					</div>
				)}
				{shown && (
					<div
						style={{
							opacity: loading ? 0.55 : 1,
							transition: 'opacity 0.15s',
							display: 'flex',
							flexDirection: 'column',
							gap: 18,
						}}
						aria-busy={loading}
					>
						<BoardView
							key={dashId}
							id={dashId}
							d={shown}
							open={setPopup}
							scope={scope}
						/>
					</div>
				)}
				{popup && shown && (
					<Popup
						spec={popup}
						dashId={dashId}
						dashTitle={shown.title}
						query={qs}
						onClose={() => setPopup(null)}
					/>
				)}
			</div>
		</div>
	);
}
