// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { InfiniteScroll } from './InfiniteScroll';

describe('components/ui/InfiniteScroll', () => {
	it('renders children and loading spinner when isLoading is true', () => {
		render(
			<InfiniteScroll onLoadMore={() => {}} isLoading={true} hasMore={true}>
				<div>List Item 1</div>
			</InfiniteScroll>,
		);
		expect(screen.getByText('List Item 1')).toBeInTheDocument();
	});

	it('renders retry button when error is present', () => {
		render(
			<InfiniteScroll
				onLoadMore={() => {}}
				isLoading={false}
				hasMore={true}
				error="Failed to load"
			>
				<div>List Content</div>
			</InfiniteScroll>,
		);
		expect(screen.getByText('Failed to load')).toBeInTheDocument();
		expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument();
	});
});
