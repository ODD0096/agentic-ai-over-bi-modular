// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

/* All dashboards in the cockpit look (photo 18): one card per dashboard with its icon, its question and the three
   headline values its own KPI tile names (`cards`), each against a year ago when the row carries the earlier value. */

import Link from 'next/link';
import { fmt, type Fmt } from '@/components/packs/charts';
import { DashboardSwitcher } from '@/components/packs/DashboardSwitcher';
import type { Catalog, Tile } from '@/components/packs/tiles';
import { n, s, tone } from './kit';
import c from '@/components/fpaCockpit/cockpit.module.css';

const ICONS: Record<string, string> = {
	'fpa-executive': '▥',
	'fpa-performance': '⌕',
	'fpa-forecast': '↗',
	'fpa-scenarios': '⛉',
	'fpa-budget-control': '⚲',
	'fpa-cycle': '⟳',
	'fpa-data': '◎',
};

type Dash = { id: string; title: string; question?: string; tiles: Tile[] };

export function CockpitAll({
	catalog,
	dashes,
}: {
	catalog: Catalog;
	dashes: Record<string, Dash | 'error'>;
}) {
	return (
		<div className={`${c.root} ff-accent-pink`}>
			<div className={c.inner}>
				<DashboardSwitcher
					items={[
						{
							key: 'all',
							href: '/dashboards',
							title: 'All dashboards',
							kind: 'curated',
						},
						...catalog.dashboards.map((d) => ({
							key: `pack:${d.id}`,
							href: `/dashboards/${d.id}`,
							title: d.title,
							kind: 'curated' as const,
						})),
					]}
					current="all"
				/>
				<h1 className={c.h1}>All dashboards</h1>
				<div className={c.allGrid}>
					{catalog.dashboards.map((d) => {
						const x = dashes[d.id];
						const kpis =
							x && x !== 'error' ? x.tiles.find((t) => t.type === 'kpis') : undefined;
						const cards =
							(kpis as (Tile & { cards?: string[] }) | undefined)?.cards ?? [];
						const rows = cards
							.map((label) => kpis?.rows.find((r) => s(r.label) === label))
							.filter((r): r is NonNullable<typeof r> => !!r)
							.slice(0, 3);
						return (
							<Link key={d.id} href={`/dashboards/${d.id}`} className={c.dashCard}>
								<div className={c.dashTop}>
									<span className={c.dashIcon} aria-hidden>
										{ICONS[d.id] ?? '◇'}
									</span>
									<span className={c.muted}>↗</span>
								</div>
								<h2 className={c.dashTitle}>{d.title}</h2>
								<p className={c.dashQ}>{d.question}</p>
								{x === 'error' ? (
									<p className={c.error}>
										The headline figures could not be read.
									</p>
								) : !x ? (
									<p className={c.empty}>Reading…</p>
								) : rows.length ? (
									<div className={c.dashVals}>
										{rows.map((r) => {
											const v = n(r.value);
											const p = n(r.prev);
											const ch =
												v !== null && p ? (v - p) / Math.abs(p) : null;
											const f = (s(r.format) as Fmt) || 'number';
											return (
												<div
													key={s(r.label)}
													style={{ minWidth: 0 }}
													title={s(r.how)}
												>
													<div className={c.kpiLabel}>{s(r.label)}</div>
													<div className={c.kpiValue}>
														{v === null ? '—' : fmt(v, f)}
													</div>
													<div className={c.kpiSub}>
														{ch !== null ? (
															<>
																<span
																	className={tone(
																		ch,
																		s(r.better) || 'up',
																	)}
																>
																	{ch > 0 ? '+' : ''}
																	{fmt(ch, 'pct')}
																</span>{' '}
																vs {s(r.vs) || 'a year ago'}
															</>
														) : (
															s(r.sub) || s(r.unit)
														)}
													</div>
												</div>
											);
										})}
									</div>
								) : null}
							</Link>
						);
					})}
				</div>
			</div>
		</div>
	);
}
