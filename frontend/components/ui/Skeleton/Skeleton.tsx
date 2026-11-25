// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { forwardRef, type HTMLAttributes } from 'react';
import { cn } from '@/core/utils/cn';
import styles from './Skeleton.module.css';

export enum SkeletonVariant {
	TEXT = 'text',
	CIRCLE = 'circle',
	RECTANGLE = 'rectangle',
}

export type SkeletonProps = HTMLAttributes<HTMLDivElement> & {
	variant?: SkeletonVariant | 'text' | 'circle' | 'rectangle';
};

export const Skeleton = forwardRef<HTMLDivElement, SkeletonProps>(
	({ className, variant = 'text', ...props }, ref) => {
		const isCircle = String(variant) === 'circle';
		const isRectangle = String(variant) === 'rectangle';

		return (
			<div
				ref={ref}
				aria-hidden="true"
				className={cn(
					styles.skeleton,
					isCircle ? 'rounded-full' : isRectangle ? 'rounded-lg' : 'rounded-md',
					className,
				)}
				{...props}
			/>
		);
	},
);
Skeleton.displayName = 'Skeleton';

export const SkeletonBlock = Skeleton;

export type SkeletonCardProps = {
	className?: string;
	rows?: number;
};

export const SkeletonCard = ({ className = '', rows = 3 }: SkeletonCardProps) => (
	<div
		aria-hidden="true"
		className={cn(
			'rounded-xl border border-zinc-200 bg-white p-5 dark:border-zinc-700 dark:bg-zinc-900/50',
			className,
		)}
	>
		<div className="flex items-center gap-3">
			<Skeleton variant="circle" className="h-10 w-10 shrink-0" />
			<div className="flex-1 space-y-2">
				<Skeleton className="h-4 w-2/5" />
				<Skeleton className="h-3 w-3/5" />
			</div>
		</div>
		<div className="mt-5 space-y-3">
			{Array.from({ length: rows }).map((_, index) => (
				<Skeleton
					key={index}
					className={cn('h-3', index === rows - 1 ? 'w-2/3' : 'w-full')}
				/>
			))}
		</div>
	</div>
);

export type SkeletonRowsProps = {
	rows: number;
};

export const SkeletonRows = ({ rows }: SkeletonRowsProps) => (
	<div className="space-y-3" aria-hidden="true">
		{Array.from({ length: rows }).map((_, index) => (
			<div key={index} className="space-y-2 px-3 py-2">
				<SkeletonBlock className="h-3 w-3/4" />
				<SkeletonBlock className="h-2.5 w-1/3" />
			</div>
		))}
	</div>
);

export type SkeletonTableProps = {
	columns?: number;
	rows?: number;
};

export const SkeletonTable = ({ columns = 4, rows = 8 }: SkeletonTableProps) => (
	<div
		aria-hidden="true"
		className="overflow-hidden rounded-lg border border-zinc-200 dark:border-zinc-700"
	>
		<div className="grid grid-flow-col auto-cols-fr gap-4 bg-zinc-100 px-4 py-3 dark:bg-zinc-800">
			{Array.from({ length: columns }).map((_, index) => (
				<SkeletonBlock key={index} className="h-3" />
			))}
		</div>
		{Array.from({ length: rows }).map((_, rowIndex) => (
			<div
				key={rowIndex}
				className="grid grid-flow-col auto-cols-fr gap-4 border-t border-zinc-100 px-4 py-3 dark:border-zinc-800"
			>
				{Array.from({ length: columns }).map((_, columnIndex) => (
					<SkeletonBlock key={columnIndex} className="h-3" />
				))}
			</div>
		))}
	</div>
);

export type SkeletonSqlBlocksProps = {
	items?: number;
	withHeading?: boolean;
};

export const SkeletonSqlBlocks = ({ items = 3, withHeading = false }: SkeletonSqlBlocksProps) => (
	<div className="space-y-4" aria-hidden="true">
		{Array.from({ length: items }).map((_, index) => (
			<div
				key={index}
				className={
					withHeading
						? 'rounded-lg border border-zinc-200 p-3 dark:border-zinc-700'
						: undefined
				}
			>
				{withHeading ? (
					<div className="mb-2 space-y-2">
						<SkeletonBlock className="h-4 w-40" />
						<SkeletonBlock className="h-3 w-64" />
					</div>
				) : null}
				<div className="overflow-hidden rounded-lg border border-zinc-200 dark:border-zinc-700">
					<div className="flex items-center justify-between border-b border-zinc-200 px-3 py-2 dark:border-zinc-700">
						<SkeletonBlock className="h-3 w-16" />
						<SkeletonBlock className="h-3 w-3" />
					</div>
					<div className="space-y-2 p-3">
						<SkeletonBlock className="h-3 w-full" />
						<SkeletonBlock className="h-3 w-5/6" />
						<SkeletonBlock className="h-3 w-2/3" />
					</div>
				</div>
			</div>
		))}
	</div>
);

export const SkeletonDetail = () => (
	<div className="flex flex-1 flex-col gap-6 p-6" aria-hidden="true">
		<div className="space-y-3">
			<SkeletonBlock className="h-7 w-64" />
			<SkeletonBlock className="h-4 w-2/5" />
		</div>
		<div className="grid grid-cols-2 gap-4">
			{Array.from({ length: 4 }).map((_, index) => (
				<div key={index} className="space-y-2">
					<SkeletonBlock className="h-3 w-1/3" />
					<SkeletonBlock className="h-5 w-full" />
				</div>
			))}
		</div>
		<SkeletonBlock variant="rectangle" className="h-36 w-full" />
		<SkeletonTable columns={3} rows={4} />
	</div>
);
