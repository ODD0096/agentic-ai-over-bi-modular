// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { plainError } from '@lib/failText';

/** A service answer in the shape the old `requests` wrapper used: the body, or `{ error: true, message }`. */
export type Settled<T> = T & { error?: boolean; message?: string };

type Service = Record<string, (...args: never[]) => Promise<unknown>>;

/** The same functions, each resolving with a `Settled` answer instead of rejecting. */
export type SettledService<S extends Service> = {
	[K in keyof S]: (...args: Parameters<S[K]>) => Promise<Settled<Awaited<ReturnType<S[K]>>>>;
};

/**
 * @deprecated Transitional. Wraps a throwing service so a legacy screen keeps its `if (res.error)` flow while it moves onto the
 * service layer. New code uses the service directly with `try/catch` or a query/mutation hook. Each screen drops this when its
 * feature slice is migrated (Phase 8 of docs/frontend-refactor); `grep -rn "Settled"` lists what is left.
 */
export const settled = <S extends Service>(service: S): SettledService<S> =>
	Object.fromEntries(
		Object.entries(service).map(([name, call]) => [
			name,
			async (...args: never[]) => {
				try {
					return await call(...args);
				} catch (failure) {
					return { error: true, message: plainError(failure) };
				}
			},
		]),
	) as unknown as SettledService<S>;
