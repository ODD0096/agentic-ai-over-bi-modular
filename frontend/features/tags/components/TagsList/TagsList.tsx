// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useRouter } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { Button } from '@components/ui/Button';
import { EmptyState } from '@components/ui/EmptyState';
import { Icon, IconName } from '@/common/icons';
import { InfiniteScroll } from '@components/ui/InfiniteScroll';
import { SearchInput } from '@components/ui/SearchInput';
import { SkeletonRows } from '@components/ui/Skeleton';
import { ButtonTheme, Size } from '@/enums/button';
import { EmptyStateVariant } from '@/enums/emptyState';
import { Action, Resource } from '@core/migration/access';
import { Can, useCan } from '@core/migration/access/useCan';
import { DeleteTagDialog } from '@features/tags/components/DeleteTagDialog';
import { TagNameDialog } from '@features/tags/components/TagNameDialog';
import { TagsTable } from '@features/tags/components/TagsTable';
import { useTagActions } from '@features/tags/hooks/useTagActions';
import { useTagsList } from '@features/tags/hooks/useTagsList';
import { TAGS_PANEL_PADDING, tagPath } from '@features/tags/paths';

/** The tags: a searchable list read a page at a time, with the dialogs to create, rename and delete. */
export const TagsList = () => {
	const t = useTranslations('tags');
	const router = useRouter();
	const canManage = useCan({ [Resource.Tag]: [Action.Manage] });
	const {
		items: tags,
		isLoading: loading,
		isLoadingMore,
		error,
		hasMore,
		loadMore,
		reload,
		query,
		setQuery,
		searching,
		hasLoaded,
	} = useTagsList();
	const { dialog, remove } = useTagActions({ onChanged: reload });

	return (
		<>
			<InfiniteScroll
				className={`flex-1 ${TAGS_PANEL_PADDING}`}
				onLoadMore={loadMore}
				isLoading={isLoadingMore}
				hasMore={hasMore}
				// Only a failed *first* page is rendered below: a failed later page keeps the rows already loaded and gets its own retry control.
				error={tags.length > 0 ? error : null}
			>
				<div className="w-full space-y-5">
					<div className="flex items-center gap-3">
						<h1 className="text-base font-semibold text-heading dark:text-zinc-100">
							{t('title')}
						</h1>
						{tags.length > 0 || searching ? (
							<Can do={{ [Resource.Tag]: [Action.Manage] }}>
								<div className="ml-auto">
									<Button
										theme={ButtonTheme.Primary}
										size={Size.REGULAR}
										type="button"
										onClick={dialog.openCreate}
										iconPosition="left"
										shadow
									>
										<Icon name={IconName.Plus} className="h-4 w-4" />
										{t('create')}
									</Button>
								</div>
							</Can>
						) : null}
					</div>

					{/* A box for narrowing a list, so there is none until there is a list: the empty state is a page about making the first
					    tag, and a search over nothing is one more control to read past. It survives a query that matches nothing, though:
					    that list is empty *because* of the box, and taking it away would leave no way to clear the query. */}
					{hasLoaded && (tags.length > 0 || searching) ? (
						<SearchInput
							value={query}
							onChange={setQuery}
							placeholder={t('searchPlaceholder')}
							aria-label={t('searchLabel')}
							className="w-full"
						/>
					) : null}

					{!loading && error != null && tags.length === 0 ? (
						<div className="rounded-lg border border-red-200/90 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-200">
							{error}
						</div>
					) : null}

					{loading ? (
						<div className="py-2" role="status" aria-label={t('loadingLabel')}>
							<SkeletonRows rows={4} />
						</div>
					) : tags.length > 0 ? (
						<TagsTable
							tags={tags}
							onOpen={(tag) => router.push(tagPath(tag.id))}
							onRename={dialog.openRename}
							onDelete={remove.request}
						/>
					) : null}

					{/* A search that matches nothing is not a deployment with no tags, so it says so and offers no first tag to make: the box
					    above is what to change. */}
					{!loading && error == null && tags.length === 0 ? (
						<EmptyState
							variant={EmptyStateVariant.Inline}
							icon={IconName.Tag}
							title={searching ? t('empty.noMatch') : t('empty.title')}
							description={searching ? undefined : t('empty.description')}
							action={
								searching || !canManage
									? undefined
									: {
											label: t('create'),
											icon: IconName.Plus,
											onClick: dialog.openCreate,
										}
							}
							className="rounded-lg border border-dashed border-zinc-300/90 bg-white/70 dark:border-zinc-600 dark:bg-zinc-900/30"
						/>
					) : null}
				</div>
			</InfiniteScroll>

			<TagNameDialog
				open={dialog.open}
				renaming={dialog.renaming != null}
				name={dialog.name}
				onNameChange={dialog.setName}
				canSubmit={dialog.canSubmit}
				submitError={dialog.submitError}
				onSubmit={dialog.submit}
				onClose={dialog.close}
			/>

			<DeleteTagDialog
				tag={remove.tag}
				deleting={remove.deleting}
				error={remove.error}
				onConfirm={remove.confirm}
				onCancel={remove.cancel}
			/>
		</>
	);
};
