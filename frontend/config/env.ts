// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { z } from 'zod';

export const DEFAULT_PYTHON_API_URL = 'http://127.0.0.1:3001';

const pythonApiUrlSchema = z.url().default(DEFAULT_PYTHON_API_URL);

/**
 * Where the Python API listens, without a trailing slash. Not a secret, so it is safe to import from shared code;
 * only a server ever reads it. A malformed value fails here with a readable message instead of at the first request.
 */
export const pythonApiUrl = (raw: string | undefined = process.env.PYTHON_API_URL): string => {
	const parsed = pythonApiUrlSchema.safeParse(raw === '' ? undefined : raw);
	if (!parsed.success) {
		throw new Error(`PYTHON_API_URL is not a valid URL: ${raw}`);
	}
	return parsed.data.replace(/\/+$/, '');
};
