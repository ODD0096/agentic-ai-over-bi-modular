// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useSearchParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { SkeletonRows } from '@components/ui/Skeleton';
import { TagDetail } from '@features/tags/components/TagDetail';
import { TagsList } from '@features/tags/components/TagsList';
import { FOCUS_PARAM, TAGS_PANEL_CLASSNAME, TAGS_PANEL_PADDING } from '@features/tags/paths';

/**
 * The Tags settings screen: the list, or one tag named by `?focus=`.
 *
 * One route rather than `/settings/tags/[tag_id]`, matching how Terms and the data catalog address a selection, and `SettingsNav` keeps
 * Tags highlighted either way, since it matches on the path.
 */
export const TagsScreen = () => {
	const focusId = useSearchParams().get(FOCUS_PARAM);
	const focused = focusId != null && focusId !== '';

	// One frame for both views: each pages its own list and so owns the element that scrolls, for the reason `TAGS_PANEL_CLASSNAME` gives.
	return (
		<main className={TAGS_PANEL_CLASSNAME}>
			{/* Keyed by the tag so switching tags remounts rather than leaving the previous tag on screen while the next one loads. */}
			{focused ? <TagDetail key={focusId} tagId={focusId} /> : <TagsList />}
		</main>
	);
};

/** The panel while the boundary above resolves, so the Suspense fallback matches. */
export const TagsScreenSkeleton = () => {
	const t = useTranslations('tags');

	return (
		<main className={TAGS_PANEL_CLASSNAME}>
			<div className={`w-full space-y-5 ${TAGS_PANEL_PADDING}`}>
				<h1 className="text-base font-semibold text-heading dark:text-zinc-100">
					{t('title')}
				</h1>
				<div className="py-2" role="status" aria-label={t('loadingLabel')}>
					<SkeletonRows rows={4} />
				</div>
			</div>
		</main>
	);
};
