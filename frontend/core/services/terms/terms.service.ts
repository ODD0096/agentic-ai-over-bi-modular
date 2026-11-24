// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import type { CertificationStatus } from '@/enums/certification';
import type {
	ColumnAttribute,
	RelatedTermCount,
	SqlAttribute,
	Term,
	TermCount,
	TermDetail,
} from '@/types/terms';
import { pageQuery } from '@core/services/pagination';
import type { ItemResponse, PageParams, PagedResponse } from '@core/services/types';

export type TermUpdatePayload = {
	name?: string;
	description?: string | null;
	name_certified?: boolean;
	description_certified?: boolean;
	/** A user id or a group id. Null clears the owner. */
	owner_id?: string | null;
};

export type ColumnAttributeUpdatePayload = {
	name?: string;
	description?: string | null;
	sample_values?: string[];
	certified?: boolean;
};

export type TermUpdateResult = ItemResponse<{
	id: string;
	name: string;
	description: string | null;
	name_certified: boolean;
	description_certified: boolean;
	certification: CertificationStatus;
	owner_id?: string | null;
}>;

export type ColumnAttributeUpdateResult = {
	data: {
		id: string;
		name: string;
		description: string | null;
		sample_values?: string[] | null;
		certified: boolean;
	};
	/** Owning term's aggregate status, recomputed server-side after the write. */
	term_certification: CertificationStatus | null;
};

export type TermsPage = {
	terms: Term[];
	/** Terms matching the filter in full, not the length of `terms`. */
	total: number;
	/**
	 * Per-term badge counts. When a `limit` was requested these describe only the terms on this page, so a caller accumulating
	 * pages must merge them into what it already holds instead of replacing it.
	 */
	column_attribute_counts: TermCount[];
	sql_attribute_counts: TermCount[];
	related_counts: RelatedTermCount[];
};

export type TermsListParams = PageParams & {
	/** Case-insensitive substring filter on the term name. */
	query?: string;
};

export const createTermService = (http: HttpClient) => ({
	list: (params?: TermsListParams) =>
		http.get<TermsPage>(endpoints.terms.list(), {
			query: {
				...(params?.query ? { query: params.query } : {}),
				...pageQuery(params),
			},
		}),

	get: (id: string) => http.get<ItemResponse<TermDetail>>(endpoints.terms.byId(id)),

	update: (id: string, payload: TermUpdatePayload) =>
		http.patch<TermUpdateResult>(endpoints.terms.byId(id), payload),

	getColumnAttributes: (id: string, params?: PageParams) =>
		http.get<PagedResponse<ColumnAttribute[]>>(endpoints.terms.columnAttributes(id), {
			query: pageQuery(params),
		}),

	updateColumnAttribute: (
		termId: string,
		attributeId: string,
		payload: ColumnAttributeUpdatePayload,
	) =>
		http.patch<ColumnAttributeUpdateResult>(
			endpoints.terms.columnAttribute(termId, attributeId),
			payload,
		),

	getSqlAttributes: (id: string, params?: PageParams) =>
		http.get<PagedResponse<SqlAttribute[]>>(endpoints.terms.sqlAttributes(id), {
			query: pageQuery(params),
		}),
});

export type TermService = ReturnType<typeof createTermService>;

export const termService = createTermService(appHttp);
