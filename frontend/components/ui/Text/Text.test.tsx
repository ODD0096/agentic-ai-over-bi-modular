// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Text } from './Text';
import { TooltipProvider } from '@/components/ui/Tooltip';

describe('components/ui/Text', () => {
	it('renders basic text content', () => {
		render(
			<TooltipProvider>
				<Text text="Hello World" />
			</TooltipProvider>,
		);
		expect(screen.getByText('Hello World')).toBeInTheDocument();
	});

	it('renders with custom element tag and variant', () => {
		render(
			<TooltipProvider>
				<Text as="h1" variant="pageTitle">
					Page Title Header
				</Text>
			</TooltipProvider>,
		);
		const heading = screen.getByRole('heading', { level: 1 });
		expect(heading).toHaveTextContent('Page Title Header');
	});
});
