// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { forwardRef } from 'react';
import { Button } from '@/components/ui/Button';
import { Icon } from '@/components/icons';
import { cn } from '@/core/utils/cn';
import styles from './SearchInput.module.css';

export type SearchInputProps = {
	value: string;
	onChange: (value: string) => void;
	placeholder?: string;
	className?: string;
	autoFocus?: boolean;
	'aria-label'?: string;
};

export const SearchInput = forwardRef<HTMLInputElement, SearchInputProps>(
	(
		{
			value,
			onChange,
			placeholder = 'Search',
			className = '',
			autoFocus = false,
			'aria-label': ariaLabel,
		},
		ref,
	) => (
		<div className={cn(styles.wrapper, className)}>
			<svg
				className="h-4 w-4 shrink-0 text-secondary dark:text-zinc-400"
				viewBox="0 0 20 20"
				fill="currentColor"
				aria-hidden="true"
			>
				<path
					fillRule="evenodd"
					d="M9 3.5a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11ZM2 9a7 7 0 1 1 12.452 4.391l3.328 3.329a.75.75 0 1 1-1.06 1.06l-3.329-3.328A7 7 0 0 1 2 9Z"
					clipRule="evenodd"
				/>
			</svg>
			<input
				ref={ref}
				type="text"
				value={value}
				onChange={(e) => onChange(e.target.value)}
				placeholder={placeholder}
				autoFocus={autoFocus}
				aria-label={ariaLabel ?? placeholder}
				className="flex-1 bg-transparent text-sm text-body outline-none placeholder:text-secondary dark:text-zinc-300 dark:placeholder:text-zinc-500"
			/>
			{value && (
				<Button
					variant="ghost"
					size="small"
					iconOnly
					type="button"
					onClick={() => onChange('')}
					aria-label="Clear search"
				>
					<Icon name="close" size={14} />
				</Button>
			)}
		</div>
	),
);

SearchInput.displayName = 'SearchInput';
