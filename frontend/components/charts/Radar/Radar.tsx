// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { EmptyState } from '@/components/ui/EmptyState';
import { PALETTE, NEGATIVE_COLOR, fmt, num, type Fmt } from '@/components/charts/shared';
import { cn } from '@/core/utils/cn';
import styles from './Radar.module.css';

export type RadarItem = {
	label: string;
	value: number;
	prev?: number;
	color?: string;
};

export type RadarProps = {
	data?: RadarItem[];
	rows?: Record<string, unknown>[];
	f?: Fmt;
	better?: 'up' | 'down' | string;
	className?: string;
	emptyMessage?: string;
};

export function Radar({
	data,
	rows,
	f = 'number',
	className,
	emptyMessage = 'No chart data available',
}: RadarProps) {
	// Support both data prop and rows prop
	const items: RadarItem[] =
		data ??
		(rows ?? []).map((r) => ({
			label: String(r.label ?? r.name ?? ''),
			value: num(r.value) ?? 0,
			prev: r.prev !== undefined && r.prev !== null ? (num(r.prev) ?? undefined) : undefined,
		}));

	if (!items || items.length === 0) {
		return <EmptyState variant="inline" title={emptyMessage} className={className} />;
	}

	const n = items.length;
	const cx = 200;
	const cy = 125;
	const R = 75;

	const max = Math.max(1e-9, ...items.map((i) => Math.abs(num(i.value) ?? 0)));

	const pt = (i: number, k: number) => {
		const ang = -Math.PI / 2 + (i / n) * 2 * Math.PI;
		return [cx + Math.cos(ang) * R * k, cy + Math.sin(ang) * R * k] as const;
	};

	const ring = (k: number) => items.map((_, i) => pt(i, k).join(',')).join(' ');

	return (
		<div className={cn(styles.wrapper, className)} dir="ltr" data-testid="radar-chart">
			<svg
				viewBox="0 0 400 250"
				className={styles.svg}
				role="img"
				aria-label="Radar: share by category"
			>
				{/* Background concentric rings */}
				{[0.33, 0.66, 1].map((k) => (
					<polygon
						key={k}
						points={ring(k)}
						fill="none"
						stroke="var(--ff-chart-grid, #e4e4e7)"
						className="stroke-zinc-200 dark:stroke-zinc-800"
					/>
				))}

				{/* Spokes */}
				{items.map((_, i) => {
					const [x, y] = pt(i, 1);
					return (
						<line
							key={i}
							x1={cx}
							y1={cy}
							x2={x}
							y2={y}
							stroke="var(--ff-chart-grid, #e4e4e7)"
							className="stroke-zinc-200 dark:stroke-zinc-800"
						/>
					);
				})}

				{/* Filled polygon */}
				<polygon
					points={items
						.map((r, i) => pt(i, Math.abs(num(r.value) ?? 0) / max).join(','))
						.join(' ')}
					fill="var(--ff-series-1, var(--ff-accent))"
					fillOpacity="0.15"
					stroke="var(--ff-series-1, var(--ff-accent))"
					strokeWidth="1.8"
					strokeLinejoin="round"
				/>

				{/* Vertex Marks & Labels */}
				{items.map((r, i) => {
					const val = num(r.value) ?? 0;
					const isNegative = val < 0;
					const [x, y] = pt(i, Math.abs(val) / max);
					const [lx, ly] = pt(i, 1.18);
					const anchor = Math.abs(lx - cx) < 10 ? 'middle' : lx > cx ? 'start' : 'end';
					const color =
						r.color ?? (isNegative ? NEGATIVE_COLOR : PALETTE[i % PALETTE.length]);

					return (
						<g key={r.label}>
							<circle
								cx={x}
								cy={y}
								r={4}
								fill={color}
								data-testid="chart-mark"
								data-value={val}
								style={{ fill: color }}
							/>
							<text
								x={lx}
								y={ly}
								textAnchor={anchor}
								className={cn(
									styles.label,
									'text-[11px] font-medium fill-current text-zinc-700 dark:text-zinc-300',
								)}
							>
								{r.label} ({fmt(val, f)})
							</text>
						</g>
					);
				})}
			</svg>
		</div>
	);
}
