// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { QueryParams } from '@core/http/types';
import type { PageParams } from './types';

/**
 * Query params for one page. Both are left out when they say nothing: the backend defaults to the head of the list and,
 * without a `limit`, to all of it, which keeps an unpaged call's URL free of noise.
 */
export const pageQuery = ({ skip, limit }: PageParams = {}): QueryParams => ({
	...(skip ? { skip } : {}),
	...(limit != null ? { limit } : {}),
});
