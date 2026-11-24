// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { forwardRef, type HTMLAttributes } from 'react';
import { cva, type VariantProps } from 'class-variance-authority';
import { cn } from '@/core/utils/cn';
import styles from './Badge.module.css';

export const badgeVariants = cva(styles.root, {
	variants: {
		variant: {
			default: 'border-transparent bg-[var(--ff-solid)] text-[var(--ff-on-solid)]',
			secondary:
				'border-transparent bg-zinc-100 text-zinc-900 dark:bg-zinc-800 dark:text-zinc-100',
			destructive: 'border-transparent bg-red-600 text-white',
			outline: 'border-zinc-300 text-body dark:border-zinc-700 dark:text-zinc-200',
			brand: 'border-transparent bg-[var(--ff-accent)]/15 text-[var(--ff-accent-text)]',
			success: 'border-transparent bg-emerald-500/15 text-emerald-600 dark:text-emerald-400',
		},
	},
	defaultVariants: {
		variant: 'default',
	},
});

export interface BadgeProps
	extends HTMLAttributes<HTMLDivElement>, VariantProps<typeof badgeVariants> {}

export const Badge = forwardRef<HTMLDivElement, BadgeProps>(
	({ className, variant, children, ...props }, ref) => {
		return (
			<div ref={ref} className={cn(badgeVariants({ variant }), className)} {...props}>
				{children}
			</div>
		);
	},
);

Badge.displayName = 'Badge';
