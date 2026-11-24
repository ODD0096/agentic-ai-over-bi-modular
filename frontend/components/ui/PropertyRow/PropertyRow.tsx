// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { CopyButton } from '@/components/ui/Button';
import { cn } from '@/core/utils/cn';
import styles from './PropertyRow.module.css';

export type PropertyRowProps = {
	label: string;
	value: string;
	monospace?: boolean;
	className?: string;
};

export const PropertyRow = ({ label, value, monospace = false, className }: PropertyRowProps) => (
	<div className={cn(styles.row, 'bg-zinc-900 dark:bg-zinc-950', className)}>
		<div className={cn(styles.header, 'border-zinc-700')}>
			<span className="text-xs font-medium text-zinc-400">{label}</span>
			{value !== '' && <CopyButton text={value} size="small" variant="ghost" />}
		</div>
		<p
			className={cn(
				'p-3 text-xs leading-relaxed wrap-anywhere text-zinc-100',
				monospace && 'font-mono',
			)}
		>
			{value || '—'}
		</p>
	</div>
);
