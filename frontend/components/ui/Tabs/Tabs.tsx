// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { forwardRef, type ComponentPropsWithoutRef, type ElementRef } from 'react';
import { Tabs as RadixTabs } from 'radix-ui';
import { cn } from '@/core/utils/cn';
import styles from './Tabs.module.css';

export const Tabs = RadixTabs.Root;

export const TabsList = forwardRef<
	ElementRef<typeof RadixTabs.List>,
	ComponentPropsWithoutRef<typeof RadixTabs.List>
>(({ className, ...props }, ref) => (
	<RadixTabs.List ref={ref} className={cn(styles.list, className)} {...props} />
));
TabsList.displayName = RadixTabs.List.displayName;

export const TabsTrigger = forwardRef<
	ElementRef<typeof RadixTabs.Trigger>,
	ComponentPropsWithoutRef<typeof RadixTabs.Trigger>
>(({ className, ...props }, ref) => (
	<RadixTabs.Trigger ref={ref} className={cn(styles.trigger, className)} {...props} />
));
TabsTrigger.displayName = RadixTabs.Trigger.displayName;

export const TabsContent = forwardRef<
	ElementRef<typeof RadixTabs.Content>,
	ComponentPropsWithoutRef<typeof RadixTabs.Content>
>(({ className, ...props }, ref) => (
	<RadixTabs.Content ref={ref} className={cn(styles.content, className)} {...props} />
));
TabsContent.displayName = RadixTabs.Content.displayName;
