// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { forwardRef, type SVGProps } from 'react';
import { cn } from '@/core/utils/cn';
import styles from './Spinner.module.css';

export interface SpinnerProps extends SVGProps<SVGSVGElement> {
	size?: number | string;
	label?: string;
}

export const Spinner = forwardRef<SVGSVGElement, SpinnerProps>(
	({ className = 'h-5 w-5', size, label, width, height, ...props }, ref) => {
		const resolvedWidth = size ?? width;
		const resolvedHeight = size ?? height;

		return (
			<svg
				ref={ref}
				viewBox="0 0 24 24"
				fill="none"
				stroke="currentColor"
				strokeWidth={2}
				strokeLinecap="round"
				strokeLinejoin="round"
				width={resolvedWidth}
				height={resolvedHeight}
				aria-hidden={label ? undefined : 'true'}
				aria-label={label}
				role={label ? 'status' : undefined}
				className={cn(styles.spinner, className)}
				{...props}
			>
				<circle cx="12" cy="12" r="10" opacity="0.25" />
				<path d="M22 12a10 10 0 0 0-10-10" />
			</svg>
		);
	},
);

Spinner.displayName = 'Spinner';
