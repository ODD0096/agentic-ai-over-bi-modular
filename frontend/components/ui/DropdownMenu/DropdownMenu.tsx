// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { forwardRef, type ComponentPropsWithoutRef, type ElementRef } from 'react';
import { DropdownMenu as RadixDropdownMenu } from 'radix-ui';
import { useModulePortal } from '@/core/theme/ModuleTheme';
import { cn } from '@/core/utils/cn';
import styles from './DropdownMenu.module.css';

export const DropdownMenu = RadixDropdownMenu.Root;
export const DropdownMenuTrigger = RadixDropdownMenu.Trigger;
export const DropdownMenuGroup = RadixDropdownMenu.Group;
export const DropdownMenuPortal = (
	props: React.ComponentProps<typeof RadixDropdownMenu.Portal>,
) => {
	const container = useModulePortal();
	return <RadixDropdownMenu.Portal container={container} {...props} />;
};
export const DropdownMenuSub = RadixDropdownMenu.Sub;
export const DropdownMenuRadioGroup = RadixDropdownMenu.RadioGroup;

export const DropdownMenuContent = forwardRef<
	ElementRef<typeof RadixDropdownMenu.Content>,
	ComponentPropsWithoutRef<typeof RadixDropdownMenu.Content>
>(({ className, sideOffset = 4, ...props }, ref) => (
	<DropdownMenuPortal>
		<RadixDropdownMenu.Content
			ref={ref}
			sideOffset={sideOffset}
			className={cn(styles.content, className)}
			{...props}
		/>
	</DropdownMenuPortal>
));
DropdownMenuContent.displayName = RadixDropdownMenu.Content.displayName;

export const DropdownMenuItem = forwardRef<
	ElementRef<typeof RadixDropdownMenu.Item>,
	ComponentPropsWithoutRef<typeof RadixDropdownMenu.Item> & {
		inset?: boolean;
	}
>(({ className, inset, ...props }, ref) => (
	<RadixDropdownMenu.Item
		ref={ref}
		className={cn(styles.item, inset && 'pl-8', className)}
		{...props}
	/>
));
DropdownMenuItem.displayName = RadixDropdownMenu.Item.displayName;

export const DropdownMenuLabel = forwardRef<
	ElementRef<typeof RadixDropdownMenu.Label>,
	ComponentPropsWithoutRef<typeof RadixDropdownMenu.Label> & {
		inset?: boolean;
	}
>(({ className, inset, ...props }, ref) => (
	<RadixDropdownMenu.Label
		ref={ref}
		className={cn(
			'px-2 py-1.5 text-xs font-semibold text-secondary',
			inset && 'pl-8',
			className,
		)}
		{...props}
	/>
));
DropdownMenuLabel.displayName = RadixDropdownMenu.Label.displayName;

export const DropdownMenuSeparator = forwardRef<
	ElementRef<typeof RadixDropdownMenu.Separator>,
	ComponentPropsWithoutRef<typeof RadixDropdownMenu.Separator>
>(({ className, ...props }, ref) => (
	<RadixDropdownMenu.Separator
		ref={ref}
		className={cn('-mx-1 my-1 h-px bg-zinc-200 dark:bg-zinc-800', className)}
		{...props}
	/>
));
DropdownMenuSeparator.displayName = RadixDropdownMenu.Separator.displayName;
