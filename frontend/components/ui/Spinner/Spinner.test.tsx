// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Spinner } from './Spinner';

describe('components/ui/Spinner', () => {
	it('renders decorative spinner with aria-hidden', () => {
		const { container } = render(<Spinner />);
		const svg = container.querySelector('svg');
		expect(svg).toBeInTheDocument();
		expect(svg).toHaveAttribute('aria-hidden', 'true');
	});

	it('renders accessible spinner with role="status" and label', () => {
		render(<Spinner label="Loading items" />);
		const spinner = screen.getByRole('status', { name: 'Loading items' });
		expect(spinner).toBeInTheDocument();
		expect(spinner).toHaveAttribute('aria-label', 'Loading items');
	});
});
