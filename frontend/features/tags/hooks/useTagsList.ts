// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { useCallback, useState } from 'react';
import { tagService } from '@core/services/tags';
import { useDebouncedValue } from '@hooks/useDebouncedValue';
import { useInfiniteList } from '@hooks/useInfiniteList';
import { plainError } from '@lib/failText';

/** As long as the Rules list waits: long enough to type a word into the box. */
const SEARCH_DEBOUNCE_MS = 1000;

/**
 * The tags list: read a page at a time, narrowed by a search the server does.
 *
 * Narrowed by a query and not by the rows on screen: with a page at a time loaded, filtering what has arrived would answer from a
 * fraction of the vocabulary. Same arrangement as the Rules list.
 */
export const useTagsList = () => {
	const [query, setQuery] = useState('');
	const debouncedQuery = useDebouncedValue(query.trim(), SEARCH_DEBOUNCE_MS);
	// Whether a first page has ever landed, so the search box is not drawn over a list that has not arrived and then withdrawn when
	// it turns out to be empty.
	const [hasLoaded, setHasLoaded] = useState(false);

	const fetchPage = useCallback(
		async (skip: number, limit: number) => {
			// The one caller that asks for authors: this is the page with the two columns that show them.
			try {
				const response = await tagService.list({
					...(debouncedQuery ? { query: debouncedQuery } : {}),
					authors: true,
					skip,
					limit,
				});
				setHasLoaded(true);
				return { items: response.data ?? [], total: response.total ?? 0 };
			} catch (failure) {
				setHasLoaded(true);
				return { error: plainError(failure) };
			}
		},
		[debouncedQuery],
	);

	const list = useInfiniteList(fetchPage, { itemKey: (tag) => tag.id });

	return { ...list, query, setQuery, searching: debouncedQuery !== '', hasLoaded };
};
