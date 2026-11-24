// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { queryOptions, useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { queryKeys } from '@core/query/keys';
import type { TagChip, TagCreateInput, TagUpdateInput } from '@/types/tags';
import { tagService } from './tags.service';

const byName = (left: TagChip, right: TagChip): number =>
	left.name.toLowerCase().localeCompare(right.name.toLowerCase());

/**
 * Every tag that exists, reduced to what a picker needs. Held as chips rather than whole tags: the dates and author ids a tag
 * also carries are dead weight in a list read on every navigation. Measured over 5k tags this is 384 KB of JSON to parse and
 * hold instead of 974 KB, but barely 4% off the wire; the saving is parse time and memory, not bytes.
 */
const readVocabulary = async (): Promise<TagChip[]> => {
	const { data } = await tagService.list();
	return (data ?? []).map((tag) => ({ id: tag.id, name: tag.name })).sort(byName);
};

export const tagQueries = {
	/**
	 * Usable from both sides of the render, which is what lets the layout prefetch exactly what the browser then subscribes
	 * to: the service reaches the backend directly on a server and the permission-gated `/api/tags` route in the browser, and
	 * that route is a plain proxy for a read that asks for no authors, so both get the same answer.
	 */
	vocabulary: () =>
		queryOptions({
			queryKey: queryKeys.tags.vocabulary(),
			queryFn: readVocabulary,
		}),
};

/**
 * Marks the vocabulary stale, so every picker holding it re-reads. What a create, rename or delete does: the pickers elsewhere
 * in the app are subscribers to this one list, and this is the whole of keeping them honest.
 */
export const invalidateTagVocabulary = (queryClient: QueryClient): Promise<void> =>
	queryClient.invalidateQueries({ queryKey: queryKeys.tags.vocabulary() });

/**
 * Adds a tag created outside the settings page to the vocabulary already loaded, rather than re-reading the list to learn
 * about a tag we just made.
 *
 * Only where one is loaded, which is not a given: the rule panel offers to create whatever was typed as soon as nothing
 * matches it, and a vocabulary that failed to read matches nothing. Adding to an empty list there would publish the new tag as
 * the entire vocabulary, a success, so the panel would stop reporting the failure too. Re-reading says what is true.
 *
 * Cancels a read in flight first: an answer given before the tag existed must not land after it.
 */
export const addTagToVocabulary = async (queryClient: QueryClient, tag: TagChip): Promise<void> => {
	const key = queryKeys.tags.vocabulary();
	await queryClient.cancelQueries({ queryKey: key });
	const held = queryClient.getQueryData<TagChip[]>(key);
	if (held === undefined) {
		await queryClient.invalidateQueries({ queryKey: key });
		return;
	}
	queryClient.setQueryData(key, [...held, tag].sort(byName));
};

/** Create a tag; the vocabulary is re-read once it is written. */
export const useCreateTag = () => {
	const queryClient = useQueryClient();
	return useMutation({
		mutationFn: (input: TagCreateInput) => tagService.create(input),
		onSuccess: () => invalidateTagVocabulary(queryClient),
	});
};

/** Rename a tag; the vocabulary is re-read once it is written. */
export const useUpdateTag = () => {
	const queryClient = useQueryClient();
	return useMutation({
		mutationFn: ({ tagId, input }: { tagId: string; input: TagUpdateInput }) =>
			tagService.update(tagId, input),
		onSuccess: () => invalidateTagVocabulary(queryClient),
	});
};

/** Delete a tag; the vocabulary is re-read once it is gone. */
export const useDeleteTag = () => {
	const queryClient = useQueryClient();
	return useMutation({
		mutationFn: (tagId: string) => tagService.delete(tagId),
		onSuccess: () => invalidateTagVocabulary(queryClient),
	});
};
