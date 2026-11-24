// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { forwardRef, type CSSProperties, type HTMLAttributes } from 'react';
import { Text } from '@/components/ui/Text';
import { Icon } from '@/components/icons';
import { cn } from '@/core/utils/cn';
import styles from './Label.module.css';

const LABEL_GREEN =
	'border-[var(--ff-accent)]/40 bg-[var(--ff-accent)]/10 text-[#4d7a00] dark:border-[var(--ff-accent)]/30 dark:bg-[var(--ff-accent)]/15 dark:text-[#a3d63a]';
const LABEL_GREEN_HOVER =
	'hover:border-[var(--ff-accent)]/70 hover:bg-[var(--ff-accent)]/20 hover:text-[#3d6200] dark:hover:border-[var(--ff-accent)]/60 dark:hover:bg-[var(--ff-accent)]/25 dark:hover:text-[#b6e05a]';
const LABEL_MUTED =
	'border-zinc-200 bg-zinc-100 text-secondary dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-500';

function zoneLabelStyle(color: string): CSSProperties {
	return { backgroundColor: `${color}26`, color, borderColor: `${color}60` };
}

export type LabelStyleProps = {
	label?: string | null;
	color?: string | null;
	muted?: boolean;
	className?: string;
};

export type LabelProps = LabelStyleProps &
	Omit<HTMLAttributes<HTMLSpanElement>, 'onClick' | 'color'> &
	(
		| {
				onClick?: () => void;
				onRemove?: never;
		  }
		| {
				onClick?: never;
				onRemove?: () => void;
				removeAriaLabel?: string;
		  }
		| {
				onClick?: never;
				onRemove?: never;
		  }
	);

export const Label = forwardRef<HTMLSpanElement, LabelProps>(
	({ label, color, muted, className, children, onClick, onRemove, style, ...props }, ref) => {
		const displayContent = children ?? label;
		const customStyle = color ? zoneLabelStyle(color) : undefined;
		const mergedStyle = customStyle ? { ...customStyle, ...style } : style;

		const baseTone = muted ? LABEL_MUTED : color ? undefined : LABEL_GREEN;

		const toneClass = onClick ? cn(baseTone, !color && !muted && LABEL_GREEN_HOVER) : baseTone;

		if (onClick) {
			return (
				<button
					type="button"
					onClick={onClick}
					style={mergedStyle}
					className={cn(styles.label, toneClass, 'cursor-pointer', className)}
				>
					<Text
						text={typeof displayContent === 'string' ? displayContent : undefined}
						fill
					>
						{displayContent}
					</Text>
				</button>
			);
		}

		if (onRemove) {
			return (
				<span
					ref={ref}
					style={mergedStyle}
					className={cn(styles.label, toneClass, 'pr-1.5', className)}
					{...props}
				>
					<Text
						text={typeof displayContent === 'string' ? displayContent : undefined}
						fill
					>
						{displayContent}
					</Text>
					<button
						type="button"
						onClick={(e) => {
							e.stopPropagation();
							onRemove();
						}}
						aria-label="Remove"
						className="ml-1 flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-secondary hover:bg-black/10 dark:hover:bg-white/10"
					>
						<Icon name="close" size={12} />
					</button>
				</span>
			);
		}

		return (
			<span
				ref={ref}
				style={mergedStyle}
				className={cn(styles.label, toneClass, className)}
				{...props}
			>
				<Text text={typeof displayContent === 'string' ? displayContent : undefined} fill>
					{displayContent}
				</Text>
			</span>
		);
	},
);

Label.displayName = 'Label';
