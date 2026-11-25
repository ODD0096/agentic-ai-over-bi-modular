// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { forwardRef, type InputHTMLAttributes } from 'react';
import { cn } from '@/core/utils/cn';
import styles from './Input.module.css';

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
	error?: boolean | string;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
	({ className, type = 'text', error, disabled, ...props }, ref) => {
		return (
			<input
				ref={ref}
				type={type}
				disabled={disabled}
				aria-invalid={Boolean(error) || undefined}
				className={cn(
					styles.root,
					'placeholder:text-zinc-400 dark:placeholder:text-zinc-500',
					error &&
						'border-red-500 focus-visible:border-red-500 focus-visible:ring-red-500',
					className,
				)}
				{...props}
			/>
		);
	},
);

Input.displayName = 'Input';
