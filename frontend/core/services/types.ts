// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/** A list answer: the rows, and how many this answer holds. */
export type ListResponse<T> = { data: T; count: number };

/** `ListResponse` for one page: `count` is this page, `total` the whole list. */
export type PagedResponse<T> = ListResponse<T> & { total: number };

/** One record in an envelope. */
export type ItemResponse<T> = { data: T };

/**
 * Window into a list endpoint. Omit `limit` for the whole list: the backend caps a requested page at 100 rows.
 */
export type PageParams = {
	skip?: number;
	limit?: number;
};
