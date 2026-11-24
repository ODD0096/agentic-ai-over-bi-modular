// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useSyncExternalStore } from 'react';
import { createPortal } from 'react-dom';
import { Button } from '@/components/ui/Button';
import { Spinner } from '@/components/ui/Spinner';
import { Icon } from '@/components/icons';
import { useModulePortal } from '@/core/theme/ModuleTheme';
import { cn } from '@/core/utils/cn';
import styles from './Toast.module.css';

export enum ToastVariant {
	Error = 'error',
	Success = 'success',
	Info = 'info',
	Loading = 'loading',
}

export type ToastVariantType = 'error' | 'success' | 'info' | 'loading' | ToastVariant;

export type ToastProps = {
	open: boolean;
	message: string;
	title?: string;
	variant?: ToastVariantType;
	onClose: () => void;
	className?: string;
};

const iconColorClass: Record<string, string> = {
	error: 'text-red-600 dark:text-red-400',
	success: 'text-emerald-600 dark:text-emerald-400',
	info: 'text-sky-600 dark:text-sky-400',
	loading: 'text-[var(--ff-accent-text)]',
};

const VariantIcon = ({ variant }: { variant: string }) => {
	const className = `h-5 w-5 shrink-0 ${iconColorClass[variant] || ''}`;

	if (variant === 'success') {
		return (
			<svg
				viewBox="0 0 24 24"
				fill="none"
				stroke="currentColor"
				strokeWidth={2}
				strokeLinecap="round"
				strokeLinejoin="round"
				aria-hidden="true"
				className={className}
			>
				<circle cx="12" cy="12" r="10" />
				<path d="M8 12l2.5 2.5L16 9" />
			</svg>
		);
	}
	if (variant === 'info') {
		return (
			<svg
				viewBox="0 0 24 24"
				fill="none"
				stroke="currentColor"
				strokeWidth={2}
				strokeLinecap="round"
				strokeLinejoin="round"
				aria-hidden="true"
				className={className}
			>
				<circle cx="12" cy="12" r="10" />
				<line x1="12" y1="16" x2="12" y2="12" />
				<line x1="12" y1="8" x2="12.01" y2="8" />
			</svg>
		);
	}
	if (variant === 'loading') {
		return <Spinner className={className} />;
	}
	return (
		<svg
			viewBox="0 0 24 24"
			fill="none"
			stroke="currentColor"
			strokeWidth={2}
			strokeLinecap="round"
			strokeLinejoin="round"
			aria-hidden="true"
			className={className}
		>
			<circle cx="12" cy="12" r="10" />
			<line x1="12" y1="8" x2="12" y2="12" />
			<line x1="12" y1="16" x2="12.01" y2="16" />
		</svg>
	);
};

const capitalizeFirst = (value: string): string =>
	value.length === 0 ? value : value.charAt(0).toUpperCase() + value.slice(1);

const subscribeHydration = () => () => {};
const getHydratedSnapshot = () => true;
const getHydratedServerSnapshot = () => false;

export const Toast = ({
	open,
	message,
	title,
	variant = 'error',
	onClose,
	className,
}: ToastProps) => {
	const container = useModulePortal();
	const mounted = useSyncExternalStore(
		subscribeHydration,
		getHydratedSnapshot,
		getHydratedServerSnapshot,
	);

	if (!mounted || !open) return null;

	const resolvedVariant = typeof variant === 'string' ? variant : String(variant);
	const resolvedTitle = title ?? (resolvedVariant === 'error' ? 'Error' : undefined);

	return createPortal(
		<div role="status" aria-live="polite" className={styles.container}>
			<div className={cn(styles.toast, className)}>
				<VariantIcon variant={resolvedVariant} />
				{resolvedTitle ? (
					<span className="text-sm font-semibold text-heading dark:text-zinc-100">
						{resolvedTitle}
					</span>
				) : null}
				<span className="text-sm text-heading dark:text-zinc-200">
					{capitalizeFirst(message)}
				</span>
				<Button
					variant="ghost"
					size="small"
					iconOnly
					type="button"
					onClick={onClose}
					aria-label="Dismiss notification"
				>
					<Icon name="close" size={14} />
				</Button>
			</div>
		</div>,
		container ?? document.body,
	);
};
