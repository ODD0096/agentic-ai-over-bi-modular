// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import {
	forwardRef,
	useEffect,
	useRef,
	useState,
	type ComponentPropsWithoutRef,
	type ElementRef,
	type ReactNode,
} from 'react';
import { createPortal } from 'react-dom';
import { Popover as RadixPopover } from 'radix-ui';
import { SelectButton } from '@/components/ui/Button';
import { useModulePortal } from '@/core/theme/ModuleTheme';
import { cn } from '@/core/utils/cn';
import styles from './Popover.module.css';

/* ---------------- Primitive Radix Popover ---------------- */

const PopoverPortal = (props: React.ComponentProps<typeof RadixPopover.Portal>) => {
	const container = useModulePortal();
	return <RadixPopover.Portal container={container} {...props} />;
};

export const PopoverPrimitive = RadixPopover.Root;
export const PopoverTrigger = RadixPopover.Trigger;
export const PopoverAnchor = RadixPopover.Anchor;

export const PopoverContent = forwardRef<
	ElementRef<typeof RadixPopover.Content>,
	ComponentPropsWithoutRef<typeof RadixPopover.Content>
>(({ className, align = 'center', sideOffset = 4, ...props }, ref) => (
	<PopoverPortal>
		<RadixPopover.Content
			ref={ref}
			align={align}
			sideOffset={sideOffset}
			className={cn(styles.content, className)}
			{...props}
		/>
	</PopoverPortal>
));
PopoverContent.displayName = RadixPopover.Content.displayName;

/* ---------------- Render-prop Popover for app backward compatibility ---------------- */

export enum PopoverAlign {
	Left = 'left',
	Right = 'right',
	Center = 'center',
	MatchTrigger = 'match-trigger',
}

const GAP = 4;
type PanelPosition = { top: number; left?: number; right?: number; width?: number };

export type RenderPropPopoverProps = {
	trigger: (props: { open: boolean; toggle: (e: React.MouseEvent) => void }) => ReactNode;
	children: (props: { close: () => void }) => ReactNode;
	align?: PopoverAlign | 'left' | 'right' | 'center' | 'match-trigger';
	panelClassName?: string;
	className?: string;
	onOpenChange?: (open: boolean) => void;
};

export const Popover = ({
	trigger,
	children,
	align = PopoverAlign.Right,
	panelClassName = '',
	className = '',
	onOpenChange,
}: RenderPropPopoverProps) => {
	const container = useModulePortal();
	const [position, setPosition] = useState<PanelPosition | null>(null);
	const anchorRef = useRef<HTMLDivElement>(null);
	const panelRef = useRef<HTMLDivElement>(null);
	const open = position != null;

	const onOpenChangeRef = useRef(onOpenChange);
	useEffect(() => {
		onOpenChangeRef.current = onOpenChange;
	}, [onOpenChange]);

	useEffect(() => {
		onOpenChangeRef.current?.(open);
	}, [open]);

	const close = () => setPosition(null);

	const updatePosition = () => {
		const anchor = anchorRef.current;
		if (anchor == null) return;
		const rect = anchor.getBoundingClientRect();
		const top = rect.bottom + GAP;

		const alignStr = String(align);
		if (alignStr === 'left' || align === PopoverAlign.Left) {
			setPosition({ top, left: rect.left });
		} else if (alignStr === 'match-trigger' || align === PopoverAlign.MatchTrigger) {
			setPosition({ top, left: rect.left, width: rect.width });
		} else {
			setPosition({ top, right: window.innerWidth - rect.right });
		}
	};

	const toggle = (e: React.MouseEvent) => {
		e.stopPropagation();
		if (open) {
			close();
		} else {
			updatePosition();
		}
	};

	useEffect(() => {
		if (!open) return;
		const onPointerDown = (e: PointerEvent) => {
			const target = e.target as Node | null;
			if (anchorRef.current?.contains(target) || panelRef.current?.contains(target)) return;
			close();
		};
		const onKeyDown = (e: KeyboardEvent) => {
			if (e.key === 'Escape') close();
		};
		window.addEventListener('pointerdown', onPointerDown);
		window.addEventListener('keydown', onKeyDown);
		window.addEventListener('resize', updatePosition);
		return () => {
			window.removeEventListener('pointerdown', onPointerDown);
			window.removeEventListener('keydown', onKeyDown);
			window.removeEventListener('resize', updatePosition);
		};
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [open]);

	return (
		<div ref={anchorRef} className={cn('inline-block', className)}>
			{trigger({ open, toggle })}
			{open &&
				createPortal(
					<div
						ref={panelRef}
						style={{
							position: 'fixed',
							top: position.top,
							left: position.left,
							right: position.right,
							width: position.width,
						}}
						className={cn(styles.content, panelClassName)}
					>
						{children({ close })}
					</div>,
					container ?? document.body,
				)}
		</div>
	);
};

/* ---------------- PopoverMenu ---------------- */

export type PopoverMenuItem = {
	label: string;
	icon?: ReactNode;
	onClick: () => void;
	danger?: boolean;
	disabled?: boolean;
};

export type PopoverMenuProps = {
	items: PopoverMenuItem[];
	trigger: (props: { open: boolean; toggle: (e: React.MouseEvent) => void }) => ReactNode;
	header?: ReactNode;
	className?: string;
};

export const PopoverMenu = ({ items, trigger, header, className = '' }: PopoverMenuProps) => (
	<Popover
		trigger={trigger}
		className={className}
		panelClassName="w-max min-w-32 whitespace-nowrap py-1"
	>
		{({ close }) => (
			<>
				{header != null && (
					<div className="mb-1 border-b border-zinc-100 pb-1 dark:border-zinc-800">
						{header}
					</div>
				)}
				{items.map((item) => (
					<SelectButton
						theme="list-item"
						disabled={item.disabled}
						key={item.label}
						onClick={() => {
							close();
							item.onClick();
						}}
						className={item.danger ? 'text-red-600 hover:text-red-700' : undefined}
					>
						{item.icon}
						<span>{item.label}</span>
					</SelectButton>
				))}
			</>
		)}
	</Popover>
);
