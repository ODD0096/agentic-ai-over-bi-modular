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

/**
 * Unlike `Button`, a select button's appearance also depends on whether it is
 * currently the chosen option, so each theme carries its own state classes.
 */
type ThemeClasses = {
	base: string;
	selected?: string;
	unselected?: string;
	danger?: string;
};

const listItemBase = 'flex w-full cursor-pointer text-left text-sm transition-colors';
const listItemSelected = 'bg-zinc-100 font-medium text-heading dark:bg-zinc-800 dark:text-zinc-100';

const themeClasses: Record<SelectButtonTheme, ThemeClasses> = {
	avatar: {
		base: 'flex h-8 w-8 items-center justify-center rounded-full bg-[var(--ff-accent)] text-xs font-semibold text-[var(--ff-on-accent,#fff)] transition-colors hover:bg-[#5e9400]',
	},
	'list-item': {
		base: `${listItemBase} items-center gap-2 rounded-md px-3 py-2`,
		selected: listItemSelected,
		unselected: 'text-body hover:bg-zinc-100 dark:text-zinc-300 dark:hover:bg-zinc-800',
		danger: 'text-red-600 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-950/40',
	},
	'list-item-link': {
		base: `${listItemBase} items-center justify-between gap-2 rounded-md px-4 py-3`,
		selected: listItemSelected,
		unselected: 'text-body hover:bg-zinc-50 dark:text-zinc-300 dark:hover:bg-zinc-800/40',
	},
	'list-item-two-line': {
		// The extra right padding keeps the two text rows clear of the trailing
		// action button that these rows are overlaid with.
		//
		// The rows stretch to the row's width rather than shrinking to their
		// text (`items-start`), so a long value has a width to be clipped
		// against instead of running past the edge.
		base: `${listItemBase} flex-col items-stretch rounded-lg px-3 py-2 pr-8`,
		selected: listItemSelected,
		unselected:
			'text-body hover:bg-zinc-100 hover:text-black dark:text-zinc-300 dark:hover:bg-zinc-800 dark:hover:text-zinc-100',
	},
	'select-field': {
		base: 'flex min-h-10 w-full cursor-pointer items-center justify-between gap-2 rounded-lg border border-zinc-300 bg-white px-3 py-2 text-left text-sm text-body transition-colors hover:border-zinc-400 focus:border-[var(--ff-accent)] focus:outline-none focus:ring-2 focus:ring-[var(--ff-accent)]/30 dark:border-zinc-600 dark:bg-zinc-900 dark:text-zinc-200',
	},
	switcher: {
		base: 'cursor-pointer rounded-md px-3 py-1.5 text-sm font-medium transition-colors',
		selected: 'bg-white text-heading shadow-sm dark:bg-zinc-700 dark:text-zinc-100',
		unselected: 'text-secondary hover:text-heading dark:text-zinc-400 dark:hover:text-zinc-200',
	},
};

const getStateClasses = (classes: ThemeClasses, selected: boolean, danger: boolean): string => {
	if (danger) return classes.danger ?? '';
	if (selected) return classes.selected ?? '';
	return classes.unselected ?? '';
};

export type SelectButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
	theme?: SelectButtonTheme | string;
	active?: boolean;
	danger?: boolean;
	selected?: boolean;
	icon?: ReactNode;
	trailing?: ReactNode;
};

export const SelectButton = forwardRef<HTMLButtonElement, SelectButtonProps>(
	(
		{
			className,
			theme = 'list-item',
			active,
			selected,
			danger = false,
			icon,
			trailing,
			children,
			...props
		},
		ref,
	) => {
		const isSelected = active ?? selected ?? false;
		const classes = themeClasses[theme as SelectButtonTheme] ?? themeClasses['list-item'];
		return (
			<button
				ref={ref}
				type="button"
				data-active={isSelected || undefined}
				aria-pressed={isSelected || undefined}
				className={cn(
					classes.base,
					getStateClasses(classes, isSelected, danger),
					className,
				)}
				{...props}
			>
				{icon && <span className="shrink-0">{icon}</span>}
				{children}
				{trailing && <span className="shrink-0">{trailing}</span>}
			</button>
		);
	},
);

SelectButton.displayName = 'SelectButton';
