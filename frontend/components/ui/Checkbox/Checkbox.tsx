// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { forwardRef, type InputHTMLAttributes, type ReactNode } from 'react';
import { Icon } from '@/components/icons';
import { cn } from '@/core/utils/cn';
import styles from './Checkbox.module.css';

export interface CheckboxProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> {
	label?: ReactNode;
}

export const Checkbox = forwardRef<HTMLInputElement, CheckboxProps>(
	({ className, checked, disabled, label, id, onChange, ...props }, ref) => {
		return (
			<label
				htmlFor={id}
				className={cn(
					'inline-flex items-center gap-2 text-sm select-none',
					disabled ? 'cursor-not-allowed opacity-50' : 'cursor-pointer',
					className,
				)}
			>
				<span className="relative flex items-center justify-center">
					<input
						ref={ref}
						id={id}
						type="checkbox"
						checked={checked}
						disabled={disabled}
						onChange={onChange}
						className="sr-only"
						{...props}
					/>
					<span
						aria-hidden="true"
						className={cn(
							styles.root,
							checked &&
								'border-[var(--ff-accent)] bg-[var(--ff-accent)] text-[var(--ff-on-accent,#1c1c1f)]',
						)}
					>
						{checked && <Icon name="check" size={12} strokeWidth={3} />}
					</span>
				</span>
				{label && <span className="text-body dark:text-zinc-200">{label}</span>}
			</label>
		);
	},
);

Checkbox.displayName = 'Checkbox';
