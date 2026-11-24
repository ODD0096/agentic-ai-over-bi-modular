// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { forwardRef, type HTMLAttributes, type KeyboardEvent, type MouseEvent } from 'react';
import { cn } from '@/core/utils/cn';
import styles from './Switch.module.css';

export interface SwitchProps extends Omit<
	HTMLAttributes<HTMLDivElement>,
	'onChange' | 'onClick' | 'onKeyDown'
> {
	checked?: boolean;
	defaultChecked?: boolean;
	disabled?: boolean;
	onChange?: (checked: boolean) => void;
	onCheckedChange?: (checked: boolean) => void;
}

export const Switch = forwardRef<HTMLDivElement, SwitchProps>(
	(
		{ checked = false, disabled = false, onChange, onCheckedChange, className, ...props },
		ref,
	) => {
		const toggle = (event: MouseEvent<HTMLDivElement> | KeyboardEvent<HTMLDivElement>) => {
			event.stopPropagation();
			const next = !checked;
			onChange?.(next);
			onCheckedChange?.(next);
		};

		const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
			if (event.key !== ' ' && event.key !== 'Enter') return;
			event.preventDefault();
			toggle(event);
		};

		return (
			<div
				ref={ref}
				role="switch"
				aria-checked={checked}
				aria-disabled={disabled || undefined}
				tabIndex={disabled ? -1 : 0}
				onClick={disabled ? undefined : toggle}
				onKeyDown={disabled ? undefined : handleKeyDown}
				className={cn(
					styles.root,
					disabled ? 'pointer-events-none cursor-default opacity-50' : 'cursor-pointer',
					checked ? 'bg-[var(--ff-accent)]' : 'bg-zinc-300 dark:bg-zinc-600',
					className,
				)}
				{...props}
			>
				<span className={cn(styles.thumb, checked ? 'translate-x-5' : 'translate-x-0.5')} />
			</div>
		);
	},
);

Switch.displayName = 'Switch';

export const Toggle = Switch;
export type ToggleProps = SwitchProps;
