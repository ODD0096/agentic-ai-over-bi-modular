// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { ReactNode } from 'react';
import { Button } from '@/components/ui/Button';
import { Icon, type RegisteredIconName } from '@/components/icons';
import { cn } from '@/core/utils/cn';
import styles from './EmptyState.module.css';

export enum EmptyStateVariant {
	Dashed = 'dashed',
	Borderless = 'borderless',
	Inline = 'inline',
	Welcome = 'welcome',
}

export type EmptyStateVariantType =
	| 'dashed'
	| 'borderless'
	| 'inline'
	| 'welcome'
	| EmptyStateVariant;

export type EmptyStateAction = {
	label: string;
	icon?: RegisteredIconName;
	onClick: () => void;
	theme?: string;
	variant?: string;
	disabled?: boolean;
};

export type EmptyStateProps = {
	title: ReactNode;
	description?: ReactNode;
	icon?: RegisteredIconName;
	illustration?: ReactNode;
	action?: EmptyStateAction;
	variant?: EmptyStateVariantType;
	className?: string;
};

type VariantStyle = {
	container: string;
	icon: string;
	title: string;
	description: string;
};

const variantStyles: Record<string, VariantStyle> = {
	dashed: {
		container:
			'min-h-[40dvh] rounded-2xl border border-dashed border-zinc-300/90 bg-white/60 p-12 dark:border-zinc-600 dark:bg-zinc-950/40',
		icon: 'h-8 w-8',
		title: 'text-sm font-medium text-body dark:text-zinc-300',
		description: 'text-xs text-secondary dark:text-zinc-400',
	},
	borderless: {
		container: 'h-full flex-1 p-8',
		icon: 'h-8 w-8',
		title: 'text-sm font-medium text-body dark:text-zinc-300',
		description: 'text-xs text-secondary dark:text-zinc-400',
	},
	inline: {
		container: 'px-6 py-8',
		icon: 'h-6 w-6',
		title: 'text-xs font-medium text-secondary dark:text-zinc-400',
		description: 'text-xs text-secondary dark:text-zinc-400',
	},
	welcome: {
		container: 'h-full flex-1 px-4 py-10',
		icon: 'h-8 w-8',
		title: 'text-lg font-semibold text-heading dark:text-zinc-200',
		description: 'text-sm text-secondary dark:text-zinc-400',
	},
};

export const EmptyState = ({
	title,
	description,
	icon,
	illustration,
	action,
	variant = 'dashed',
	className = '',
}: EmptyStateProps) => {
	const currentStyle = variantStyles[variant as string] || variantStyles.dashed;

	return (
		<div className={cn(styles.container, currentStyle.container, className)}>
			{illustration ??
				(icon && (
					<Icon
						name={icon}
						className={cn(currentStyle.icon, 'text-disabled dark:text-zinc-600')}
					/>
				))}
			<div className="space-y-1">
				<h4 className={currentStyle.title}>{title}</h4>
				{description && <p className={currentStyle.description}>{description}</p>}
			</div>
			{action && (
				<Button
					onClick={action.onClick}
					variant="secondary"
					theme={action.theme}
					disabled={action.disabled}
					size="small"
					className="mt-2"
				>
					{action.icon && <Icon name={action.icon} className="h-4 w-4 mr-1.5" />}
					{action.label}
				</Button>
			)}
		</div>
	);
};
