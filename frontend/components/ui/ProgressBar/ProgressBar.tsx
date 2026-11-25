// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { forwardRef } from 'react';
import { cn } from '@/core/utils/cn';
import styles from './ProgressBar.module.css';

export enum ProgressBarKind {
	Determinate = 'determinate',
	Indeterminate = 'indeterminate',
}

const trackSizeClasses: Record<string, string> = {
	small: 'h-1',
	sm: 'h-1',
	regular: 'h-1.5',
	default: 'h-1.5',
	large: 'h-2',
	lg: 'h-2',
};

const clampPercent = (value: number): number => Math.min(100, Math.max(0, value));

export type ProgressBarProps = {
	size?: 'small' | 'regular' | 'large' | 'sm' | 'default' | 'lg' | string;
	className?: string;
	'aria-label'?: string;
	label?: string;
	showValue?: boolean;
	kind?: ProgressBarKind | 'determinate' | 'indeterminate';
	value?: number;
};

export const ProgressBar = forwardRef<HTMLDivElement, ProgressBarProps>(
	(
		{
			size = 'regular',
			className = '',
			label,
			showValue = false,
			'aria-label': ariaLabel = label || 'Progress',
			kind = 'determinate',
			value = 0,
		},
		ref,
	) => {
		const isIndeterminate =
			String(kind) === 'indeterminate' || kind === ProgressBarKind.Indeterminate;
		const percent = isIndeterminate ? 0 : clampPercent(value);
		const displayPercent = Math.round(percent);
		const showHeader = Boolean(label) || (showValue && !isIndeterminate);
		const sizeClass = trackSizeClasses[size] || 'h-1.5';

		return (
			<div ref={ref} className={cn('w-full', className)}>
				{showHeader ? (
					<div className="mb-1.5 flex items-center justify-between gap-3 text-xs text-secondary">
						{label ? <span>{label}</span> : <span />}
						{showValue && !isIndeterminate ? (
							<span className="tabular-nums">{displayPercent}%</span>
						) : null}
					</div>
				) : null}
				<div
					role="progressbar"
					aria-label={ariaLabel}
					aria-valuemin={isIndeterminate ? undefined : 0}
					aria-valuemax={isIndeterminate ? undefined : 100}
					aria-valuenow={isIndeterminate ? undefined : displayPercent}
					aria-valuetext={isIndeterminate ? undefined : `${displayPercent}%`}
					className={cn(styles.track, 'bg-zinc-200 dark:bg-zinc-700', sizeClass)}
				>
					{isIndeterminate ? (
						<div
							className={cn(
								styles.indicator,
								sizeClass,
								'w-1/3 motion-safe:animate-progress-indeterminate',
							)}
						/>
					) : (
						<div
							className={cn(styles.indicator, sizeClass)}
							style={{ width: `${displayPercent}%` }}
						/>
					)}
				</div>
			</div>
		);
	},
);

ProgressBar.displayName = 'ProgressBar';
