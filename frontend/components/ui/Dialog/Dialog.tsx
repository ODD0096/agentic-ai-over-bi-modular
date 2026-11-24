// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import {
	forwardRef,
	type ComponentPropsWithoutRef,
	type ElementRef,
	type HTMLAttributes,
	type ReactNode,
} from 'react';
import { Dialog as RadixDialog } from 'radix-ui';
import { Icon } from '@/components/icons';
import { useModulePortal } from '@/core/theme/ModuleTheme';
import { cn } from '@/core/utils/cn';
import styles from './Dialog.module.css';

export const Dialog = RadixDialog.Root;
export const DialogTrigger = RadixDialog.Trigger;
export const DialogPortal = (props: React.ComponentProps<typeof RadixDialog.Portal>) => {
	const container = useModulePortal();
	return <RadixDialog.Portal container={container} {...props} />;
};
export const DialogClose = RadixDialog.Close;

export const DialogOverlay = forwardRef<
	ElementRef<typeof RadixDialog.Overlay>,
	ComponentPropsWithoutRef<typeof RadixDialog.Overlay>
>(({ className, ...props }, ref) => (
	<RadixDialog.Overlay ref={ref} className={cn(styles.overlay, className)} {...props} />
));
DialogOverlay.displayName = RadixDialog.Overlay.displayName;

export const DialogContent = forwardRef<
	ElementRef<typeof RadixDialog.Content>,
	ComponentPropsWithoutRef<typeof RadixDialog.Content> & { hideClose?: boolean }
>(({ className, children, hideClose = false, ...props }, ref) => (
	<DialogPortal>
		<DialogOverlay />
		<RadixDialog.Content ref={ref} className={cn(styles.content, className)} {...props}>
			{children}
			{!hideClose && (
				<RadixDialog.Close className="absolute right-4 top-4 rounded-sm opacity-70 transition-opacity hover:opacity-100 focus:outline-none cursor-pointer">
					<Icon name="close" size={16} />
					<span className="sr-only">Close</span>
				</RadixDialog.Close>
			)}
		</RadixDialog.Content>
	</DialogPortal>
));
DialogContent.displayName = RadixDialog.Content.displayName;

export const DialogHeader = ({ className, ...props }: HTMLAttributes<HTMLDivElement>) => (
	<div
		className={cn('flex flex-col space-y-1.5 text-center sm:text-left', className)}
		{...props}
	/>
);
DialogHeader.displayName = 'DialogHeader';

export const DialogFooter = ({ className, ...props }: HTMLAttributes<HTMLDivElement>) => (
	<div
		className={cn('flex flex-col-reverse sm:flex-row sm:justify-end sm:space-x-2', className)}
		{...props}
	/>
);
DialogFooter.displayName = 'DialogFooter';

export const DialogTitle = forwardRef<
	ElementRef<typeof RadixDialog.Title>,
	ComponentPropsWithoutRef<typeof RadixDialog.Title>
>(({ className, ...props }, ref) => (
	<RadixDialog.Title
		ref={ref}
		className={cn('text-lg font-semibold leading-none tracking-tight text-heading', className)}
		{...props}
	/>
));
DialogTitle.displayName = RadixDialog.Title.displayName;

export const DialogDescription = forwardRef<
	ElementRef<typeof RadixDialog.Description>,
	ComponentPropsWithoutRef<typeof RadixDialog.Description>
>(({ className, ...props }, ref) => (
	<RadixDialog.Description
		ref={ref}
		className={cn('text-sm text-secondary', className)}
		{...props}
	/>
));
DialogDescription.displayName = RadixDialog.Description.displayName;

/* Backward compatible Modal */
export type ModalProps = {
	open: boolean;
	onClose: () => void;
	children: ReactNode;
	className?: string;
	overlayClassName?: string;
	align?: 'center' | 'top';
};

export const Modal = ({ open, onClose, children, className, align = 'center' }: ModalProps) => {
	return (
		<Dialog open={open} onOpenChange={(isOpen) => !isOpen && onClose()}>
			<DialogContent
				hideClose
				className={cn(align === 'top' && 'top-16 translate-y-0', className)}
			>
				{children}
			</DialogContent>
		</Dialog>
	);
};
