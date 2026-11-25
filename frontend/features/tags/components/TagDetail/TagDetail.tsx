// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useRouter } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { formatDate } from '@/common/date';
import { EmptyState } from '@components/ui/EmptyState';
import { Icon, IconName } from '@/common/icons';
import { InfiniteScroll } from '@components/ui/InfiniteScroll';
import { SkeletonBlock, SkeletonTable } from '@components/ui/Skeleton';
import { useBreadcrumbTrail } from '@/contexts/BreadcrumbContext';
import { EmptyStateVariant } from '@/enums/emptyState';
import type { TagItem } from '@/types/tags';
import { TaggedItemsTable } from '@features/tags/components/TaggedItemsTable';
import { useTagDetail } from '@features/tags/hooks/useTagDetail';
import { TAGS_PANEL_PADDING, TAGS_PATH } from '@features/tags/paths';
import { tagItemPath } from '@features/tags/utils/tagItemPath';

/**
 * One tag and everything it labels.
 *
 * Read-only: tags are applied from the object's own page (the Tags section on a term, say), so this is where you see what a tag has
 * come to mean across the deployment, not where you edit it. That is also why every row opens that page: it is where the labelling can
 * actually be changed. A tag nothing carries gets the empty state rather than a blank table.
 */
export const TagDetail = ({ tagId }: { tagId: string }) => {
	const t = useTranslations('tags.detail');
	const router = useRouter();
	const { tag, error, items } = useTagDetail(tagId);

	// An item with nowhere to open does nothing; see `tagItemPath` for when that happens.
	const open = (item: TagItem) => {
		const path = tagItemPath(item);
		if (path != null) router.push(path);
	};

	useBreadcrumbTrail(tag == null ? [] : [{ label: tag.name }]);

	// Nothing to head the page with, so it gets its own screen rather than an error banner under a blank title. The action matters: the
	// trail ends at "Tags" here, and a crumb the reader is already on is not a way back.
	if (error != null) {
		return (
			<div className={`w-full space-y-5 ${TAGS_PANEL_PADDING}`}>
				<EmptyState
					icon={IconName.Tag}
					title={t('unavailableTitle')}
					description={error}
					action={{ label: t('back'), onClick: () => router.push(TAGS_PATH) }}
				/>
			</div>
		);
	}

	return (
		<InfiniteScroll
			className={`flex-1 ${TAGS_PANEL_PADDING}`}
			onLoadMore={items.loadMore}
			isLoading={items.isLoadingMore}
			hasMore={items.hasMore}
			// Only a failed *first* page is rendered below: a failed later page keeps the rows already loaded and gets its own retry control.
			error={items.items.length > 0 ? items.error : null}
		>
			<div className="w-full space-y-5">
				<div className="flex items-center gap-2">
					<Icon
						name={IconName.Tag}
						className="h-5 w-5 shrink-0 text-body dark:text-zinc-300"
					/>
					{tag == null ? (
						<SkeletonBlock className="h-5 w-48" />
					) : (
						<>
							<h1 className="min-w-0 truncate text-base font-semibold text-heading dark:text-zinc-100">
								{tag.name}
							</h1>
							{/* How many objects carry the tag, which a scrolled list cannot say by its length: what is on screen is as far as the
							    reader has got, not how far there is to go. Withheld until a page has landed, since a list that failed to load has no
							    count rather than a count of none. */}
							<span className="ml-auto shrink-0 text-xs text-secondary dark:text-zinc-400">
								{items.isLoading || items.error != null
									? null
									: t('taggedCount', { count: items.total })}
								{t('created', { date: formatDate(tag.created) })}
							</span>
						</>
					)}
				</div>

				{!items.isLoading && items.error != null && items.items.length === 0 ? (
					<div className="rounded-lg border border-red-200/90 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-200">
						{items.error}
					</div>
				) : null}

				{items.isLoading ? (
					<div role="status" aria-label={t('loadingItems')}>
						<SkeletonTable columns={5} rows={4} />
					</div>
				) : null}

				{items.items.length > 0 ? (
					<TaggedItemsTable items={items.items} onOpen={open} />
				) : null}

				{!items.isLoading && items.error == null && items.items.length === 0 ? (
					<EmptyState
						variant={EmptyStateVariant.Inline}
						icon={IconName.Tag}
						title={t('emptyTitle')}
						description={t('emptyDescription')}
						className="rounded-lg border border-dashed border-zinc-300/90 bg-white/70 dark:border-zinc-600 dark:bg-zinc-900/30"
					/>
				) : null}
			</div>
		</InfiniteScroll>
	);
};
