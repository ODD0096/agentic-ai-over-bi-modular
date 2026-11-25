// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { CopyButton } from '@/components/ui/Button';
import { cn } from '@/core/utils/cn';
import styles from './SqlBlock.module.css';

export type SqlBlockProps = {
	sql: string;
	label?: string;
	className?: string;
};

export const SqlBlock = ({ sql, label = 'SQL', className }: SqlBlockProps) => (
	<div className={cn(styles.wrapper, 'bg-zinc-900 dark:bg-zinc-950', className)}>
		<div className={cn(styles.header, 'border-zinc-700')}>
			<span className="text-xs font-medium text-zinc-400">{label}</span>
			<CopyButton text={sql} size="small" variant="ghost" />
		</div>
		<pre className="p-3 text-xs leading-relaxed whitespace-pre-wrap wrap-anywhere text-[var(--ff-accent-text)]">
			<code>{sql}</code>
		</pre>
	</div>
);

export type SqlEditorProps = {
	value: string;
	onChange: (value: string) => void;
	label?: string;
	placeholder?: string;
	rows?: number;
	className?: string;
};

export const SqlEditor = ({
	value,
	onChange,
	label = 'SQL',
	placeholder = 'SELECT ...',
	rows = 8,
	className,
}: SqlEditorProps) => (
	<div
		className={cn(
			styles.wrapper,
			'bg-zinc-900 dark:bg-zinc-950 focus-within:ring-2 focus-within:ring-[var(--ff-accent)]/30',
			className,
		)}
	>
		<div className={cn(styles.header, 'border-zinc-700')}>
			<span className="text-xs font-medium text-zinc-400">{label}</span>
			<CopyButton text={value} size="small" variant="ghost" />
		</div>
		<textarea
			value={value}
			onChange={(e) => onChange(e.target.value)}
			placeholder={placeholder}
			rows={rows}
			className="w-full resize-y bg-transparent p-3 font-mono text-xs leading-relaxed text-[var(--ff-accent-text)] outline-none placeholder:text-zinc-600"
		/>
	</div>
);
