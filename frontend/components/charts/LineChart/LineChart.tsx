// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { EmptyState } from '@/components/ui/EmptyState';
import { PALETTE, NEGATIVE_COLOR, niceTicks, fmt, num, type Fmt } from '@/components/charts/shared';
import { cn } from '@/core/utils/cn';
import styles from './LineChart.module.css';

export type LineChartDataPoint = {
	x: string | number;
	[key: string]: string | number | null | undefined;
};

export type LineChartProps = {
	data: LineChartDataPoint[];
	series?: string[];
	f?: Fmt;
	height?: number;
	className?: string;
	emptyMessage?: string;
};

export function LineChart({
	data = [],
	series = [],
	f = 'number',
	height = 240,
	className,
	emptyMessage = 'No chart data available',
}: LineChartProps) {
	if (!data || data.length === 0) {
		return <EmptyState variant="inline" title={emptyMessage} className={className} />;
	}

	const activeSeries =
		series.length > 0
			? series
			: Object.keys(data[0] || {}).filter((k) => k !== 'x' && typeof data[0][k] === 'number');

	if (activeSeries.length === 0) {
		return <EmptyState variant="inline" title={emptyMessage} className={className} />;
	}

	// Compute values min and max
	let min = Infinity;
	let max = -Infinity;
	for (const d of data) {
		for (const s of activeSeries) {
			const v = num(d[s]);
			if (v !== null) {
				if (v < min) min = v;
				if (v > max) max = v;
			}
		}
	}

	if (!Number.isFinite(min) || !Number.isFinite(max)) {
		min = 0;
		max = 100;
	} else if (min === max) {
		min = min > 0 ? 0 : min - 10;
		max = max + 10;
	}

	const padding = { top: 20, right: 24, bottom: 32, left: 48 };
	const width = 600;
	const innerW = width - padding.left - padding.right;
	const innerH = height - padding.top - padding.bottom;

	const ticks = niceTicks(min, max, 4);
	const yMin = ticks[0];
	const yMax = ticks[ticks.length - 1];
	const yRange = yMax - yMin || 1;

	const getX = (index: number) =>
		padding.left + (data.length > 1 ? (index / (data.length - 1)) * innerW : innerW / 2);
	const getY = (v: number) => padding.top + innerH - ((v - yMin) / yRange) * innerH;

	return (
		<div className={cn(styles.wrapper, className)} dir="ltr" data-testid="line-chart">
			<svg viewBox={`0 0 ${width} ${height}`} className={styles.svg} aria-label="Line Chart">
				{/* Grid lines & Y axis */}
				{ticks.map((t) => {
					const y = getY(t);
					return (
						<g key={t} className="text-zinc-500">
							<line
								x1={padding.left}
								x2={width - padding.right}
								y1={y}
								y2={y}
								stroke="currentColor"
								strokeDasharray="2 2"
								strokeOpacity={0.2}
							/>
							<text
								x={padding.left - 8}
								y={y + 4}
								textAnchor="end"
								fontSize={11}
								fill="currentColor"
								className="fill-current"
							>
								{fmt(t, f)}
							</text>
						</g>
					);
				})}

				{/* X axis labels */}
				{data.map((d, i) => (
					<text
						key={i}
						x={getX(i)}
						y={height - 10}
						textAnchor="middle"
						fontSize={11}
						fill="currentColor"
						className="fill-secondary text-secondary"
					>
						{d.x}
					</text>
				))}

				{/* Series lines & marks */}
				{activeSeries.map((s, seriesIdx) => {
					const strokeColor = PALETTE[seriesIdx % PALETTE.length];
					const points: { x: number; y: number; val: number }[] = [];

					data.forEach((d, i) => {
						const v = num(d[s]);
						if (v !== null) {
							points.push({ x: getX(i), y: getY(v), val: v });
						}
					});

					const pathD = points
						.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x} ${p.y}`)
						.join(' ');

					return (
						<g key={s} data-series={s}>
							<path
								d={pathD}
								fill="none"
								stroke={strokeColor}
								strokeWidth={2}
								strokeLinecap="round"
								strokeLinejoin="round"
							/>
							{points.map((p, i) => (
								<circle
									key={i}
									cx={p.x}
									cy={p.y}
									r={3.5}
									fill={p.val < 0 ? NEGATIVE_COLOR : strokeColor}
									className={styles.point}
									data-testid="chart-mark"
									data-value={p.val}
								/>
							))}
						</g>
					);
				})}
			</svg>
		</div>
	);
}
