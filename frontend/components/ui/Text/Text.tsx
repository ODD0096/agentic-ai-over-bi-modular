// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useCallback, useRef, useState, type ReactNode } from 'react';
import { Tooltip } from '@/components/ui/Tooltip';
import { cn } from '@/core/utils/cn';
import styles from './Text.module.css';

export enum TextVariant {
	Inherit = 'inherit',
	PageTitle = 'pageTitle',
	CardTitle = 'cardTitle',
	Heading = 'heading',
	Subheading = 'subheading',
	Body = 'body',
	Strong = 'strong',
	Caption = 'caption',
	Detail = 'detail',
	Label = 'label',
	Overline = 'overline',
}

export type TextVariantType =
	| 'inherit'
	| 'pageTitle'
	| 'cardTitle'
	| 'heading'
	| 'subheading'
	| 'body'
	| 'strong'
	| 'caption'
	| 'detail'
	| 'label'
	| 'overline'
	| TextVariant;

type TextElement = 'span' | 'p' | 'div' | 'h1' | 'h2' | 'h3' | 'h4';

export type TextProps = {
	text?: string;
	children?: ReactNode;
	lines?: 1 | 2 | 3;
	as?: TextElement;
	variant?: TextVariantType;
	fill?: boolean;
	focusable?: boolean;
	className?: string;
};

const CLAMP_CLASS = {
	1: 'block truncate',
	2: 'line-clamp-2 whitespace-pre-wrap wrap-anywhere',
	3: 'line-clamp-3 whitespace-pre-wrap wrap-anywhere',
} as const;

const VARIANT_CLASS: Record<string, string> = {
	inherit: '',
	pageTitle: 'text-2xl font-semibold tracking-tight text-heading dark:text-zinc-100',
	cardTitle: 'text-base font-semibold tracking-tight text-body dark:text-zinc-100',
	heading: 'text-sm font-semibold text-heading dark:text-zinc-100',
	subheading: 'text-sm font-medium text-heading dark:text-zinc-100',
	body: 'text-sm text-body dark:text-zinc-300',
	strong: 'font-medium',
	caption: 'text-xs text-secondary dark:text-zinc-500',
	detail: 'text-xs leading-5 text-secondary dark:text-zinc-400',
	label: 'text-xs font-semibold text-secondary dark:text-zinc-400',
	overline: 'text-xs font-semibold uppercase tracking-wide text-secondary dark:text-zinc-400',
};

export const Text = ({
	text,
	children,
	lines = 1,
	as = 'span',
	variant = 'inherit',
	fill = false,
	focusable = false,
	className,
}: TextProps) => {
	const elementRef = useRef<HTMLSpanElement | null>(null);
	const [tooltip, setTooltip] = useState('');
	const Element = as as 'span';

	const measure = useCallback(() => {
		const el = elementRef.current;
		if (el == null) return;
		const clipped =
			lines > 1 ? el.scrollHeight > el.clientHeight + 1 : el.scrollWidth > el.clientWidth;
		setTooltip(clipped ? text?.trim() || el.textContent || '' : '');
	}, [text, lines]);

	const attach = useCallback(
		(el: HTMLSpanElement | null) => {
			elementRef.current = el;
			if (el != null) measure();
		},
		[measure],
	);

	const line = (
		<Element
			ref={attach}
			onPointerEnter={measure}
			onFocus={measure}
			tabIndex={focusable && tooltip !== '' ? 0 : undefined}
			className={cn(
				'min-w-0',
				fill && 'flex-1',
				CLAMP_CLASS[lines],
				VARIANT_CLASS[variant as string] || '',
				className,
			)}
		>
			{children ?? text}
		</Element>
	);

	if (tooltip === '') return line;

	return (
		<Tooltip
			slotContent={tooltip}
			side="bottom"
			align="start"
			className={styles.tooltipContent}
		>
			{line}
		</Tooltip>
	);
};
