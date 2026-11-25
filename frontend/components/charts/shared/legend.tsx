// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useState } from 'react';
import { cn } from '@/core/utils/cn';

export type LegendItem = { label: string; color: string; dashed?: boolean; band?: boolean };

export function Legend({
	items,
	className,
}: {
	items: { label: string; color: string; dashed?: boolean }[];
	className?: string;
}) {
	return (
		<div className={cn('flex flex-wrap items-center gap-4 text-xs text-secondary', className)}>
			{items.map((it) => (
				<span key={it.label} className="inline-flex items-center gap-1.5">
					<span
						className="inline-block h-2 w-3 rounded-sm"
						style={{
							backgroundColor: it.color,
							borderTop: it.dashed ? '1px dashed currentColor' : undefined,
						}}
					/>
					<span>{it.label}</span>
				</span>
			))}
		</div>
	);
}

export function useOff(): [ReadonlySet<string>, (label: string) => void] {
	const [off, setOff] = useState<Set<string>>(() => new Set());
	const toggle = (label: string) => {
		setOff((prev) => {
			const next = new Set(prev);
			if (next.has(label)) next.delete(label);
			else next.add(label);
			return next;
		});
	};
	return [off, toggle];
}
