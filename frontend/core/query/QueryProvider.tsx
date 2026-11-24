// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import '@lib/zod-jitless';
import { QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { getQueryClient } from './queryClient';

/**
 * The browser-side cache every `useQuery` in the app reads from.
 *
 * Mounted at the root so a list read on one page is not read again on the next: the query key is what makes two components
 * asking for the same thing one request. Server components hand their reads to it through `HydrationBoundary`, so the first
 * render already holds them.
 */
export const QueryProvider = ({ children }: { children: ReactNode }) => (
	<QueryClientProvider client={getQueryClient()}>{children}</QueryClientProvider>
);
