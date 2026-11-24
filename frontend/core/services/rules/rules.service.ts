// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import type { Rule, RuleCreateInput, RuleUpdateInput } from '@/types/rules';
import { pageQuery } from '@core/services/pagination';
import type { ItemResponse, PageParams, PagedResponse } from '@core/services/types';

/** One page of rules, optionally narrowed by a search. */
export type RulesListParams = PageParams & {
	/** Case-insensitive substring, matched against a rule's name and against the names of the tags it applies. */
	query?: string;
};

/**
 * Rule-based tags: a saved search, and the tags applied to everything it matches. All of it is backed by the `rule` table.
 * Both calls that take an id answer 404 when the rule is gone, which means the list the caller acted from is stale.
 *
 * There is no read of a single rule. Every screen that shows one shows a row of the list, so a rule is rendered from the page
 * it was listed on rather than fetched again, and the authors that page resolved come with it.
 */
export const createRuleService = (http: HttpClient) => ({
	/** One page of rules, ordered by name, with `total` counting the whole match so a caller knows when to stop asking. */
	list: (params?: RulesListParams) =>
		http.get<PagedResponse<Rule[]>>(endpoints.rules.list(), {
			query: {
				...(params?.query ? { query: params.query } : {}),
				...pageQuery(params),
			},
		}),

	/**
	 * Save a rule, and get back its id alone: the dialog closes on success and the list re-reads, so everything else about the
	 * stored rule arrives from `list` rather than from an echo of what was posted.
	 *
	 * Tags go up as whole objects so a client can post the ones it is already holding; only the ids are taken (see
	 * `RuleTagRef`), because a rule reads its tags back through a join on the tag table.
	 *
	 * 400 for a body that could never be a rule; 409 when another rule already holds the name; 404 when a tag id is not a tag,
	 * which means the picker's list is stale. The error's `message` is the backend's own wording in every case.
	 */
	create: (input: RuleCreateInput) =>
		http.post<ItemResponse<{ id: string }>>(endpoints.rules.list(), input),

	/**
	 * Rename a rule. Answers with the whole rule, whose `modified` the edit has advanced. What the rule labelled is untouched:
	 * those rows name the rule by id, so every one of them reads under the new name. 400 for a blank name and 409 for one
	 * another rule holds; its own name, and a change of case alone, are not conflicts.
	 */
	update: (ruleId: string, input: RuleUpdateInput) =>
		http.patch<ItemResponse<Rule>>(endpoints.rules.byId(ruleId), input),

	/**
	 * Delete a rule, and say what becomes of the tags it applied. By default the labels go with the rule (they exist because it
	 * matched), and a tag those labels were the whole of goes too, unless another rule applies it. `keepTags` leaves them where
	 * they are, attributed to whoever wrote the rule; nothing is emptied that way, so no tag is deleted either. Tags applied by
	 * hand are untouched either way. Keeping them is not a detach-and-reattach: recreating the same rule will not adopt them.
	 */
	delete: (ruleId: string, options?: { keepTags?: boolean }) =>
		http.delete<ItemResponse<{ id: string }>>(endpoints.rules.byId(ruleId), {
			query: options?.keepTags ? { keep_tags: true } : undefined,
		}),
});

export type RuleService = ReturnType<typeof createRuleService>;

export const ruleService = createRuleService(appHttp);
