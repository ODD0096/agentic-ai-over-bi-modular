// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Badge } from './Badge';

describe('components/ui/Badge', () => {
	it('renders with children text', () => {
		render(<Badge>Verified</Badge>);
		expect(screen.getByText('Verified')).toBeInTheDocument();
	});

	it('renders different variants', () => {
		const { rerender } = render(<Badge variant="secondary">Secondary</Badge>);
		expect(screen.getByText('Secondary')).toBeInTheDocument();

		rerender(<Badge variant="brand">Brand</Badge>);
		expect(screen.getByText('Brand')).toBeInTheDocument();

		rerender(<Badge variant="outline">Outline</Badge>);
		expect(screen.getByText('Outline')).toBeInTheDocument();
	});
});
