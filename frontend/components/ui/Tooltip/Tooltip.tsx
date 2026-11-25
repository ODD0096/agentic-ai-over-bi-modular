// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import {
	Tooltip as CoreTooltip,
	TooltipProvider as CoreTooltipProvider,
	type TooltipProps as CoreTooltipProps,
	type TooltipProviderProps as CoreTooltipProviderProps,
} from '@nvidia/foundations-react-core';
import { forwardRef, type ReactNode } from 'react';
import { cn } from '@/core/utils/cn';
import styles from './Tooltip.module.css';

export interface TooltipProps extends Omit<CoreTooltipProps, 'slotContent' | 'content'> {
	content?: ReactNode;
	slotContent?: ReactNode;
	children: ReactNode;
	className?: string;
}

export const Tooltip = forwardRef<HTMLDivElement, TooltipProps>(
	({ content, slotContent, children, className, ...props }, ref) => {
		const resolvedContent = content ?? slotContent;
		return (
			<CoreTooltip
				ref={ref}
				slotContent={resolvedContent}
				className={cn(styles.tooltip, className)}
				{...props}
			>
				{children}
			</CoreTooltip>
		);
	},
);

Tooltip.displayName = 'Tooltip';

export const TooltipProvider = ({ children, ...props }: CoreTooltipProviderProps) => {
	return <CoreTooltipProvider {...props}>{children}</CoreTooltipProvider>;
};
