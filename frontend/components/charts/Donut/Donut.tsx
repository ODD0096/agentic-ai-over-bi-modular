// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { EmptyState } from '@/components/ui/EmptyState';
import { PALETTE, NEGATIVE_COLOR, fmt, num, type Fmt } from '@/components/charts/shared';
import { cn } from '@/core/utils/cn';
import styles from './Donut.module.css';

export type DonutSegment = {
	label: string;
	value: number;
	color?: string;
};

export type DonutProps = {
	data: DonutSegment[];
	f?: Fmt;
	size?: number;
	centerLabel?: string;
	className?: string;
	emptyMessage?: string;
};

function computeSegments(data: DonutSegment[], total: number, circumference: number) {
	let accumulated = 0;
	return data.map((seg, idx) => {
		const val = num(seg.value) ?? 0;
		const isNegative = val < 0;
		const pct = Math.max(0, val) / total;
		const strokeDasharray = `${pct * circumference} ${circumference}`;
		const strokeDashoffset = -accumulated * circumference;
		accumulated += pct;
		const color = seg.color ?? (isNegative ? NEGATIVE_COLOR : PALETTE[idx % PALETTE.length]);
		return {
			seg,
			val,
			strokeDasharray,
			strokeDashoffset,
			color,
		};
	});
}

export function Donut({
	data = [],
	f = 'number',
	size = 180,
	centerLabel,
	className,
	emptyMessage = 'No chart data available',
}: DonutProps) {
	if (!data || data.length === 0) {
		return <EmptyState variant="inline" title={emptyMessage} className={className} />;
	}

	const total = data.reduce((acc, d) => acc + Math.max(0, num(d.value) ?? 0), 0) || 1;
	const radius = size / 2;
	const strokeWidth = 24;
	const normalizedRadius = radius - strokeWidth / 2;
	const circumference = normalizedRadius * 2 * Math.PI;

	const segments = computeSegments(data, total, circumference);

	return (
		<div className={cn(styles.wrapper, className)} dir="ltr" data-testid="donut-chart">
			<div
				className="relative flex items-center justify-center"
				style={{ width: size, height: size }}
			>
				<svg
					width={size}
					height={size}
					viewBox={`0 0 ${size} ${size}`}
					className="rotate-[-90deg]"
				>
					{segments.map(({ seg, val, strokeDasharray, strokeDashoffset, color }) => (
						<circle
							key={seg.label}
							data-testid="chart-mark"
							data-value={val}
							cx={radius}
							cy={radius}
							r={normalizedRadius}
							fill="transparent"
							stroke={color}
							strokeWidth={strokeWidth}
							strokeDasharray={strokeDasharray}
							strokeDashoffset={strokeDashoffset}
							className={styles.segment}
						/>
					))}
				</svg>
				<div className="absolute inset-0 flex flex-col items-center justify-center text-center pointer-events-none">
					<span className="text-xs text-secondary">{centerLabel ?? 'Total'}</span>
					<span className="text-base font-semibold tabular-nums text-heading">
						{fmt(total, f)}
					</span>
				</div>
			</div>
		</div>
	);
}
