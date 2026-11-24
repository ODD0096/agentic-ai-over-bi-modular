// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { ReactElement, ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, type RenderOptions } from '@testing-library/react';
import { NextIntlClientProvider } from 'next-intl';
import { englishMessages } from './messages';

const createTestQueryClient = () =>
	new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });

const Providers = ({ children, client }: { children: ReactNode; client: QueryClient }) => (
	<NextIntlClientProvider locale="en" messages={englishMessages}>
		<QueryClientProvider client={client}>{children}</QueryClientProvider>
	</NextIntlClientProvider>
);

/**
 * Render with the app's providers. Later phases add theme, i18n and store providers here, so
 * component tests never wire them by hand.
 */
export const renderWithProviders = (
	ui: ReactElement,
	{ client = createTestQueryClient(), ...options }: RenderOptions & { client?: QueryClient } = {},
) => ({
	client,
	...render(ui, {
		wrapper: ({ children }) => <Providers client={client}>{children}</Providers>,
		...options,
	}),
});
