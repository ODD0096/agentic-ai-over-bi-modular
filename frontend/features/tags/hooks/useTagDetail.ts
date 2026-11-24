// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { useCallback, useEffect, useState } from 'react';
import { tagService } from '@core/services/tags';
import { useInfiniteList } from '@hooks/useInfiniteList';
import { plainError } from '@lib/failText';
import type { Tag } from '@/types/tags';

/**
 * One tag and everything it labels. Two reads rather than one, and the second is paged: a tag applied by a rule lands on everything a
 * search matched, and goes on landing on whatever matches later, so what a tag labels is a list without a known ceiling. The rows are
 * read a page at a time as the reader scrolls, while the tag itself (the name the page is titled with) is one small read that does not
 * wait for them.
 */
export const useTagDetail = (tagId: string) => {
	// No loading flag beside these: the two reads render independently, and a tag that has not arrived is `tag == null`, which is what the
	// title skeletons on. One flag covering both would tie the table to the title.
	const [tag, setTag] = useState<Tag | null>(null);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		let cancelled = false;
		tagService.get(tagId).then(
			(response) => {
				if (cancelled) return;
				setError(null);
				setTag(response.data ?? null);
			},
			(failure) => {
				if (cancelled) return;
				setError(plainError(failure));
				setTag(null);
			},
		);
		return () => {
			cancelled = true;
		};
	}, [tagId]);

	const fetchItemsPage = useCallback(
		async (skip: number, limit: number) => {
			try {
				const response = await tagService.targets(tagId, { skip, limit });
				return { items: response.data ?? [], total: response.total ?? 0 };
			} catch (failure) {
				return { error: plainError(failure) };
			}
		},
		[tagId],
	);

	// An object can only carry a tag once, so a row cannot legitimately repeat, but a label applied while the reader is scrolling shifts
	// every later row into the next window, which is exactly when a page re-sends one it already sent.
	const items = useInfiniteList(fetchItemsPage, { itemKey: (item) => `${item.type}:${item.id}` });

	return { tag, error, items };
};
