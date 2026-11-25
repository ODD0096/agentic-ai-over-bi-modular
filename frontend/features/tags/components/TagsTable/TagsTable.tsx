// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { Button } from '@components/ui/Button';
import { formatDate } from '@/common/date';
import { Icon, IconName } from '@/common/icons';
import { PopoverMenu } from '@components/ui/Popover';
import { DataTable } from '@components/ui/Table';
import { Text } from '@components/ui/Text';
import { ButtonTheme, Size } from '@/enums/button';
import { Action, Resource } from '@core/migration/access';
import { useCan } from '@core/migration/access/useCan';
import { isProtectedTag } from '@lib/tags';
import type { TableColumn } from '@/types/table';
import type { Tag } from '@/types/tags';
import { tagPath } from '@features/tags/paths';
import { CELL_LINE, TagAuthorCell } from '@features/tags/components/TagAuthorCell';

type TagsTableProps = {
	tags: Tag[];
	onOpen: (tag: Tag) => void;
	onRename: (tag: Tag) => void;
	onDelete: (tag: Tag) => void;
};

/**
 * Both timestamps are serialised from one row by one serialiser, so an untouched tag has them byte-identical and no date parsing is
 * needed to tell. Rendering the creation date twice would read as an edit that never happened.
 */
const isUntouched = (tag: Tag): boolean => tag.modified === tag.created;

export const TagsTable = ({ tags, onOpen, onRename, onDelete }: TagsTableProps) => {
	const t = useTranslations('tags');
	const canManage = useCan({ [Resource.Tag]: [Action.Manage] });

	const columns: TableColumn<Tag>[] = [
		{
			key: 'name',
			header: t('columns.name'),
			// A real link rather than the row's click handler alone: it keeps middle-click and "open in new tab" on the tag's name. The
			// row stays clickable too, so the whole width still opens the tag.
			cell: (tag) => (
				<Link
					href={tagPath(tag.id)}
					prefetch={false}
					onClick={(e) => e.stopPropagation()}
					className="flex min-w-0 items-center gap-3"
				>
					<Icon
						name={IconName.Tag}
						className="h-4 w-4 shrink-0 text-secondary dark:text-zinc-500"
					/>
					<Text text={tag.name} />
				</Link>
			),
			className: 'text-heading dark:text-zinc-200',
		},
		{
			key: 'created_by',
			header: t('columns.createdBy'),
			width: 'w-40',
			cell: (tag) => <TagAuthorCell author={tag.created_by_user} />,
		},
		{
			key: 'created',
			header: t('columns.createdDate'),
			width: 'w-32',
			nowrap: true,
			headerClassName: 'text-right',
			className: `text-right ${CELL_LINE}`,
			cell: (tag) => formatDate(tag.created),
		},
		{
			key: 'modified_by',
			header: t('columns.modifiedBy'),
			width: 'w-40',
			// Blank rather than an author for a tag nothing has edited: there is no editor at all, which is what the date column says as "Never".
			cell: (tag) =>
				isUntouched(tag) ? null : <TagAuthorCell author={tag.modified_by_user} />,
		},
		{
			key: 'modified',
			header: t('columns.modifiedDate'),
			width: 'w-32',
			nowrap: true,
			headerClassName: 'text-right',
			className: `text-right ${CELL_LINE}`,
			cell: (tag) => (isUntouched(tag) ? t('never') : formatDate(tag.modified)),
		},
		{
			key: 'actions',
			header: t('columns.actions'),
			width: 'w-20',
			nowrap: true,
			headerClassName: 'text-right',
			cell: (tag) =>
				isProtectedTag(tag) || !canManage ? null : (
					// Stop propagation so opening the menu never also opens the tag.
					<span
						role="presentation"
						onClick={(e) => e.stopPropagation()}
						className="flex justify-end"
					>
						<PopoverMenu
							items={[
								{
									label: t('menu.rename'),
									icon: <Icon name={IconName.Pencil} className="h-3.5 w-3.5" />,
									onClick: () => onRename(tag),
								},
								{
									label: t('menu.delete'),
									icon: <Icon name={IconName.Trash} className="h-3.5 w-3.5" />,
									onClick: () => onDelete(tag),
									danger: true,
								},
							]}
							trigger={({ toggle }) => (
								<Button
									theme={ButtonTheme.IconNeutral}
									size={Size.SMALL}
									iconOnly
									type="button"
									onClick={toggle}
									aria-label={t('menu.actionsFor', { name: tag.name })}
								>
									<Icon name={IconName.DotsVertical} className="h-4 w-4" />
								</Button>
							)}
						/>
					</span>
				),
		},
	];

	return (
		<DataTable
			columns={columns}
			rows={tags}
			rowKey={(tag) => tag.id}
			onRowClick={onOpen}
			rowClickIsPointerShortcut
			containerClassName="overflow-hidden rounded-lg border border-zinc-200/90 bg-white/90 shadow-sm ring-1 ring-zinc-950/[0.04] dark:border-zinc-700/90 dark:bg-zinc-950/50 dark:ring-white/[0.06]"
			bodyClassName="divide-y divide-zinc-200/90 dark:divide-zinc-700/90"
		/>
	);
};
