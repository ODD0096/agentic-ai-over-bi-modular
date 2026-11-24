// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { forwardRef, type ButtonHTMLAttributes } from 'react';
import { cva, type VariantProps } from 'class-variance-authority';
import { cn } from '@/core/utils/cn';
import styles from './Button.module.css';

export const buttonVariants = cva(styles.root, {
	variants: {
		variant: {
			default:
				'border border-transparent bg-[var(--ff-solid)] text-[var(--ff-on-solid)] hover:opacity-90 disabled:bg-zinc-100 disabled:text-disabled dark:disabled:bg-zinc-800 dark:disabled:text-zinc-500',
			primary:
				'border border-transparent bg-[var(--ff-solid)] text-[var(--ff-on-solid)] hover:opacity-90 disabled:bg-zinc-100 disabled:text-disabled dark:disabled:bg-zinc-800 dark:disabled:text-zinc-500',
			secondary:
				'border border-zinc-300 bg-white text-body hover:border-[var(--ff-accent)] hover:bg-[var(--ff-accent)]/10 hover:text-[#5e9400] dark:border-zinc-600 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-[var(--ff-accent)]/20 dark:hover:text-[#a3d63a] disabled:border-transparent disabled:bg-zinc-100 disabled:text-disabled dark:disabled:bg-zinc-800 dark:disabled:text-zinc-500',
			outline:
				'border border-[var(--ff-accent)] bg-white text-[#5e9400] hover:bg-[#5e9400] hover:text-white dark:bg-zinc-900 dark:hover:bg-[#5e9400] disabled:border-zinc-300 disabled:bg-transparent disabled:text-disabled dark:disabled:border-zinc-600 dark:disabled:text-zinc-500',
			danger: 'border border-transparent bg-red-600 text-white hover:bg-red-700 disabled:bg-zinc-100 disabled:text-disabled dark:disabled:bg-zinc-800 dark:disabled:text-zinc-500',
			destructive:
				'border border-transparent bg-red-600 text-white hover:bg-red-700 disabled:bg-zinc-100 disabled:text-disabled dark:disabled:bg-zinc-800 dark:disabled:text-zinc-500',
			'danger-outline':
				'border border-red-500 bg-white text-red-600 hover:bg-red-600 hover:text-white dark:border-red-500 dark:bg-zinc-900 dark:text-red-400 dark:hover:bg-red-600 disabled:border-zinc-300 disabled:bg-white disabled:text-disabled dark:disabled:border-zinc-600 dark:disabled:bg-zinc-900 dark:disabled:text-zinc-500',
			'danger-subtle':
				'border border-red-300 bg-white text-red-600 hover:bg-red-50 dark:border-red-800 dark:bg-zinc-900 dark:text-red-400 dark:hover:bg-red-950/30 disabled:border-zinc-300 disabled:bg-white disabled:text-disabled dark:disabled:border-zinc-600 dark:disabled:bg-zinc-900 dark:disabled:text-zinc-500',
			ghost: 'border border-transparent bg-transparent text-body hover:bg-[var(--ff-accent)]/10 hover:text-[#5e9400] dark:text-zinc-300 dark:hover:bg-[var(--ff-accent)]/20 dark:hover:text-[#a3d63a] disabled:text-disabled disabled:hover:bg-transparent dark:disabled:text-zinc-500',
			minimal:
				'border border-transparent bg-transparent text-body hover:bg-[var(--ff-accent)]/10 hover:text-[#5e9400] dark:text-zinc-300 dark:hover:bg-[var(--ff-accent)]/20 dark:hover:text-[#a3d63a] disabled:text-disabled disabled:hover:bg-transparent dark:disabled:text-zinc-500',
			icon: 'border border-transparent bg-transparent text-secondary hover:bg-[var(--ff-accent)]/10 hover:text-[#5e9400] dark:hover:bg-[var(--ff-accent)]/20 dark:hover:text-[#a3d63a] disabled:text-disabled disabled:hover:bg-transparent dark:disabled:text-zinc-600',
			'icon-neutral':
				'border border-transparent bg-transparent text-secondary hover:bg-zinc-100 hover:text-body dark:hover:bg-zinc-700 dark:hover:text-zinc-200 disabled:text-disabled disabled:hover:bg-transparent dark:disabled:text-zinc-600',
			'icon-danger':
				'border border-transparent bg-transparent text-secondary hover:text-red-600 dark:text-zinc-400 dark:hover:text-red-400 disabled:text-disabled disabled:hover:bg-transparent dark:disabled:text-zinc-600',
			soft: 'border border-[var(--ff-accent)]/40 bg-white text-[#4d7a00] hover:bg-[var(--ff-accent)]/10 dark:border-[var(--ff-accent)]/40 dark:bg-zinc-900 dark:text-[#a3d63a] dark:hover:bg-[var(--ff-accent)]/15 disabled:border-zinc-300 disabled:bg-white disabled:text-disabled dark:disabled:border-zinc-600 dark:disabled:bg-zinc-900 dark:disabled:text-zinc-500',
		},
		size: {
			default: 'h-9 text-sm px-4 rounded-lg',
			regular: 'h-9 text-sm px-4 rounded-lg',
			sm: 'h-[26px] text-xs px-2 rounded-md',
			small: 'h-[26px] text-xs px-2 rounded-md',
			lg: 'h-10 text-sm px-4 rounded-xl',
			large: 'h-10 text-sm px-4 rounded-xl',
			icon: 'h-9 w-9 p-0 rounded-lg',
		},
	},
	defaultVariants: {
		variant: 'default',
		size: 'default',
	},
});

export type ButtonVariant = NonNullable<VariantProps<typeof buttonVariants>['variant']>;
export type ButtonSize = NonNullable<VariantProps<typeof buttonVariants>['size']>;

export type IconPosition = 'left' | 'right';

export interface ButtonProps
	extends ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
	theme?: string;
	loading?: boolean;
	iconPosition?: IconPosition;
	iconOnly?: boolean;
	noPadding?: boolean;
	rounded?: boolean;
	full?: boolean;
	shadow?: boolean;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
	(
		{
			className,
			variant,
			theme,
			size,
			loading = false,
			iconPosition,
			iconOnly = false,
			noPadding = false,
			rounded = false,
			full = false,
			shadow = false,
			disabled = false,
			type = 'button',
			children,
			...props
		},
		ref,
	) => {
		// Map theme prop to variant if variant is not explicitly set
		const resolvedVariant = (variant ?? (theme as ButtonVariant)) || 'default';
		const resolvedSize = iconOnly ? 'icon' : size || 'default';

		return (
			<button
				ref={ref}
				type={type}
				disabled={disabled || loading}
				aria-busy={loading || undefined}
				className={cn(
					buttonVariants({ variant: resolvedVariant, size: resolvedSize }),
					noPadding && 'p-0',
					rounded && 'rounded-full',
					iconPosition && 'gap-1.5',
					full && 'w-full',
					shadow && 'shadow-sm',
					className,
				)}
				{...props}
			>
				{children}
			</button>
		);
	},
);

Button.displayName = 'Button';
