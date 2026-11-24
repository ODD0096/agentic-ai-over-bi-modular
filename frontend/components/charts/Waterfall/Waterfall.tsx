// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { EmptyState } from '@/components/ui/EmptyState';
import {
	PALETTE,
	NEGATIVE_COLOR,
	POSITIVE_COLOR,
	fmt,
	num,
	type Fmt,
} from '@/components/charts/shared';
import { cn } from '@/core/utils/cn';
import styles from './Waterfall.module.css';

export type WaterfallItem = {
	step: string;
	value: number;
	kind?: 'start' | 'delta' | 'end' | string;
};

export type WaterfallProps = {
	data?: WaterfallItem[];
	rows?: Record<string, unknown>[];
	f?: Fmt;
	className?: string;
	emptyMessage?: string;
};

export function Waterfall({
	data,
	rows,
	f = 'number',
	className,
	emptyMessage = 'No chart data available',
}: WaterfallProps) {
	const items: WaterfallItem[] =
		data ??
		(rows ?? []).map((r) => ({
			step: String(r.step ?? r.label ?? r.name ?? ''),
			value: num(r.value) ?? 0,
			kind: (r.kind as WaterfallItem['kind']) ?? 'delta',
		}));

	if (!items || items.length === 0) {
		return <EmptyState variant="inline" title={emptyMessage} className={className} />;
	}

	const steps: { label: string; v: number; kind: string; from: number; to: number }[] = [];
	let run = 0;
	for (let i = 0; i < items.length; i++) {
		const r = items[i];
		const v = num(r.value) ?? 0;
		// default first item to start, last to end if not specified
		const kind = r.kind ?? (i === 0 ? 'start' : i === items.length - 1 ? 'end' : 'delta');
		let from = 0;
		let to = v;
		if (kind === 'start') {
			run = v;
			from = 0;
			to = v;
		} else if (kind === 'delta') {
			from = run;
			to = run + v;
			run = to;
		} else if (kind === 'end') {
			from = 0;
			to = v;
		}
		steps.push({ label: r.step, v, kind, from, to });
	}

	const all = steps.flatMap((s) => (s.kind === 'delta' ? [s.from, s.to] : [0, s.to]));
	const minAll = Math.min(0, ...all);
	const hi = Math.max(0, ...all);
	const span = hi - minAll || 1;
	const pos = (v: number) => ((v - minAll) / span) * 100;

	return (
		<div className={cn(styles.wrapper, className)} dir="ltr" data-testid="waterfall-chart">
			<div className="flex flex-col gap-2">
				{steps.map((s, index) => {
					const a = s.kind === 'delta' ? Math.min(s.from, s.to) : Math.min(0, s.to);
					const b = s.kind === 'delta' ? Math.max(s.from, s.to) : Math.max(0, s.to);
					const isDelta = s.kind === 'delta';
					const isNegative = isDelta ? s.v < 0 : false;
					const barColor = isDelta
						? isNegative
							? NEGATIVE_COLOR
							: POSITIVE_COLOR
						: PALETTE[1] || 'var(--ff-ink-series)';

					const leftPct = pos(a);
					const widthPct = Math.max(pos(b) - pos(a), 1);

					return (
						<div key={`${s.label}-${index}`} className="flex flex-col gap-1">
							<div className="flex items-center justify-between text-xs text-secondary">
								<span
									className={cn(
										'font-medium',
										s.kind !== 'delta'
											? 'text-heading font-semibold'
											: 'text-zinc-600 dark:text-zinc-300',
									)}
								>
									{s.label}
								</span>
								<span
									className={cn(
										'font-medium tabular-nums',
										isNegative ? 'text-bad' : 'text-heading',
									)}
								>
									{isDelta && s.v >= 0 ? '+' : ''}
									{fmt(s.v, f)}
								</span>
							</div>
							<div className="relative h-4 w-full rounded bg-zinc-100 dark:bg-zinc-800">
								<div
									data-testid="chart-mark"
									data-value={s.v}
									className={cn(
										styles.bar,
										'absolute top-0 h-full rounded transition-all',
									)}
									style={{
										left: `${leftPct}%`,
										width: `${widthPct}%`,
										backgroundColor: barColor,
									}}
								/>
							</div>
						</div>
					);
				})}
			</div>
		</div>
	);
}
