// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { EmptyState } from './EmptyState';

describe('components/ui/EmptyState', () => {
	it('renders title and description', () => {
		render(
			<EmptyState title="No data found" description="Try refining your query or filters." />,
		);
		expect(screen.getByText('No data found')).toBeInTheDocument();
		expect(screen.getByText('Try refining your query or filters.')).toBeInTheDocument();
	});

	it('renders action button and triggers click callback', async () => {
		const onClick = vi.fn();
		render(<EmptyState title="Empty" action={{ label: 'Create new', onClick }} />);
		const button = screen.getByRole('button', { name: 'Create new' });
		await userEvent.click(button);
		expect(onClick).toHaveBeenCalledTimes(1);
	});
});
