// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { AUTHORS_PARAM, AUTHORS_PARAM_ON } from '@/constants/tags';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import type { TagItemType } from '@/enums/tags';
import type {
	Tag,
	TagChip,
	TagCreateInput,
	TagItem,
	TagTarget,
	TagUpdateInput,
} from '@/types/tags';
import { pageQuery } from '@core/services/pagination';
import type { ItemResponse, ListResponse, PageParams, PagedResponse } from '@core/services/types';

/** One page of tags, optionally narrowed by a search. */
export type TagsListParams = PageParams & {
	/** Case-insensitive substring, matched against a tag's name. */
	query?: string;
	/** Resolve `created_by` / `modified_by` to the accounts they name (see `AUTHORS_PARAM`). Only the settings list has columns for them. */
	authors?: boolean;
};

/**
 * Every call throws an `ApiError` on failure; a 404 on a single tag means the list the caller opened it from is stale, and a
 * 409 on create or rename means the name is taken, its `message` being the backend's own wording.
 */
export const createTagService = (http: HttpClient) => ({
	/**
	 * Tags ordered by name, with `total` counting the whole match. Called both ways on purpose: the settings list passes
	 * `skip`/`limit` and reads a window, the tag picker passes nothing and gets the whole vocabulary to narrow in the
	 * browser (`total` equals `count` for it).
	 */
	list: (params?: TagsListParams) =>
		http.get<PagedResponse<Tag[]>>(endpoints.tags.list(), {
			query: {
				...(params?.query ? { query: params.query } : {}),
				...(params?.authors ? { [AUTHORS_PARAM]: AUTHORS_PARAM_ON } : {}),
				...pageQuery(params),
			},
		}),

	/** One tag, always with its authors: it is read once per detail page, which shows who curated it. */
	get: (tagId: string) =>
		http.get<ItemResponse<Tag>>(endpoints.tags.byId(tagId), {
			query: { [AUTHORS_PARAM]: AUTHORS_PARAM_ON },
		}),

	/**
	 * One page of the objects a tag labels, ordered by name. Its own read rather than a field on the tag: a tag applied by a
	 * rule can end up on the whole catalog, so this is the list the page scrolls. An existing tag labelling nothing answers
	 * with an empty page.
	 */
	targets: (tagId: string, params?: PageParams) =>
		http.get<PagedResponse<TagItem[]>>(endpoints.tags.targets(tagId), {
			query: pageQuery(params),
		}),

	create: (input: TagCreateInput) => http.post<ItemResponse<Tag>>(endpoints.tags.list(), input),

	/** Answers with the whole tag, whose `modified` the rename has advanced, so a row is redrawn from this and not from what was sent. */
	update: (tagId: string, input: TagUpdateInput) =>
		http.patch<ItemResponse<Tag>>(endpoints.tags.byId(tagId), input),

	delete: (tagId: string) =>
		http.delete<ItemResponse<{ id: string }>>(endpoints.tags.byId(tagId)),

	/**
	 * Label an object with a tag. Attach and detach answer with the **object's** tags afterwards, not the tag that moved, so a
	 * caller redraws its chips from the response instead of trusting its own optimistic edit. Attaching a tag the object
	 * already carries succeeds and returns the same list.
	 */
	attach: (tagId: string, target: TagTarget) =>
		http.post<ListResponse<TagChip[]>>(endpoints.tags.targets(tagId), target),

	detach: (tagId: string, type: TagItemType, itemId: string) =>
		http.delete<ListResponse<TagChip[]>>(endpoints.tags.target(tagId, type, itemId)),
});

export type TagService = ReturnType<typeof createTagService>;

export const tagService = createTagService(appHttp);
