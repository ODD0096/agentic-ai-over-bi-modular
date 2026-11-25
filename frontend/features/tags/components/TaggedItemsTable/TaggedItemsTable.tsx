// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useTranslations } from 'next-intl';
import { formatDate } from '@/common/date';
import { Icon, IconName } from '@/common/icons';
import { DataTable } from '@components/ui/Table';
import { TagItemType } from '@/enums/tags';
import type { TableColumn } from '@/types/table';
import type { TagItem } from '@/types/tags';
import { TaggedByCell } from '@features/tags/components/TaggedByCell';

/** The message key of each kind of tagged object, under `tags.detail.types`. */
const TYPE_KEYS = {
	[TagItemType.Term]: 'term',
	[TagItemType.Table]: 'table',
	[TagItemType.Column]: 'column',
	[TagItemType.ColumnAttribute]: 'columnAttribute',
	[TagItemType.SqlAttribute]: 'sqlAttribute',
} as const satisfies Record<TagItemType, string>;

// The same icon each kind is drawn with in global search (`SEARCH_TYPE_ICON`), since these rows lead to the same objects, and a kind that
// changed its mark between the two screens would read as another kind.
const TYPE_ICONS: Record<TagItemType, IconName> = {
	[TagItemType.Term]: IconName.Terms,
	[TagItemType.Table]: IconName.Table,
	[TagItemType.Column]: IconName.Column,
	[TagItemType.ColumnAttribute]: IconName.Key,
	[TagItemType.SqlAttribute]: IconName.CodeBracket,
};

const rowKey = (item: TagItem) => `${item.type}:${item.id}`;

type TaggedItemsTableProps = {
	items: TagItem[];
	onOpen: (item: TagItem) => void;
};

/** Everything a tag labels, one row per object. A row opens the object's own page, where the labelling can be changed. */
export const TaggedItemsTable = ({ items, onOpen }: TaggedItemsTableProps) => {
	const t = useTranslations('tags.detail');

	const columns: TableColumn<TagItem>[] = [
		{
			key: 'name',
			header: t('columns.name'),
			truncate: true,
			title: (item) => item.name,
			cell: (item) => (
				<span className="flex min-w-0 items-center gap-2">
					<Icon
						name={TYPE_ICONS[item.type]}
						className="h-4 w-4 shrink-0 text-secondary dark:text-zinc-500"
					/>
					<span className="min-w-0 truncate text-heading dark:text-zinc-200">
						{item.name}
					</span>
				</span>
			),
		},
		{
			key: 'type',
			header: t('columns.type'),
			width: 'w-44',
			nowrap: true,
			className: 'text-body dark:text-zinc-400',
			cell: (item) => t(`types.${TYPE_KEYS[item.type]}`),
		},
		{
			key: 'path',
			header: t('columns.location'),
			truncate: true,
			title: (item) => item.path ?? '',
			className: 'text-body dark:text-zinc-400',
			// Only a term has no location: it is a glossary entry, not a catalog object.
			cell: (item) => item.path ?? '—',
		},
		{
			key: 'tagged_by',
			header: t('columns.taggedBy'),
			width: 'w-48',
			nowrap: true,
			cell: (item) => <TaggedByCell item={item} />,
		},
		{
			key: 'tagged',
			header: t('columns.tagged'),
			width: 'w-32',
			nowrap: true,
			className: 'text-secondary dark:text-zinc-400',
			cell: (item) => formatDate(item.tagged),
		},
	];

	return (
		<DataTable
			columns={columns}
			rows={items}
			rowKey={rowKey}
			// A row-wide handler rather than a link in the Name cell, because the whole row is what a reader aims at, and `Table` gives Enter
			// and Space the same effect, which is the part a bare `onClick` would lose.
			onRowClick={onOpen}
			containerClassName="rounded-lg border border-zinc-200/90 bg-white/90 shadow-sm ring-1 ring-zinc-950/[0.04] dark:border-zinc-700/90 dark:bg-zinc-950/50 dark:ring-white/[0.06]"
		/>
	);
};
