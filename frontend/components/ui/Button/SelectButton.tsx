// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from 'react';
import { cn } from '@/core/utils/cn';

export type SelectButtonTheme =
	| 'avatar'
	| 'list-item'
	| 'list-item-link'
	| 'list-item-two-line'
	| 'select-field'
	| 'switcher';

export type SelectButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
	theme?: SelectButtonTheme | string;
	active?: boolean;
	selected?: boolean;
	icon?: ReactNode;
	trailing?: ReactNode;
};

export const SelectButton = forwardRef<HTMLButtonElement, SelectButtonProps>(
	(
		{ className, theme = 'list-item', active, selected, icon, trailing, children, ...props },
		ref,
	) => {
		const isSelected = active ?? selected;
		return (
			<button
				ref={ref}
				type="button"
				data-active={isSelected || undefined}
				className={cn(
					'flex items-center text-sm font-medium transition-colors cursor-pointer',
					theme === 'select-field' &&
						'h-9 w-full justify-between rounded-lg border border-zinc-300 bg-white px-3 text-body hover:border-[var(--ff-accent)] dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200',
					theme === 'list-item' &&
						'w-full gap-2 rounded-md px-2 py-1.5 text-secondary hover:bg-[var(--ff-hover-bg)] hover:text-body',
					theme === 'switcher' &&
						'rounded-md px-3 py-1 text-secondary data-[active]:bg-[var(--ff-surface-3)] data-[active]:text-body',
					className,
				)}
				{...props}
			>
				{icon && <span className="shrink-0">{icon}</span>}
				<span className="truncate flex-1 text-left">{children}</span>
				{trailing && <span className="shrink-0">{trailing}</span>}
			</button>
		);
	},
);

SelectButton.displayName = 'SelectButton';
