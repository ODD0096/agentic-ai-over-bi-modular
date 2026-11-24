// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Icon } from './Icon';

describe('components/icons/Icon', () => {
	it('renders decorative icon with aria-hidden="true" when no label is provided', () => {
		const { container } = render(<Icon name="chevron-down" />);
		const el = container.querySelector('svg, span');
		expect(el).toBeInTheDocument();
		expect(el).toHaveAttribute('aria-hidden', 'true');
		expect(el).not.toHaveAttribute('aria-label');
	});

	it('renders accessible icon with role="img" and aria-label when label is provided', () => {
		render(<Icon name="chevron-down" label="Expand menu" />);
		const img = screen.getByRole('img', { name: 'Expand menu' });
		expect(img).toBeInTheDocument();
		expect(img).toHaveAttribute('aria-label', 'Expand menu');
		expect(img).not.toHaveAttribute('aria-hidden');
	});

	it('applies custom size to width and height', () => {
		const { container } = render(<Icon name="chevron-down" size={24} />);
		const svg = container.querySelector('svg');
		expect(svg).toHaveAttribute('width', '24');
		expect(svg).toHaveAttribute('height', '24');
	});

	it('returns null for unregistered icon name', () => {
		const { container } = render(<Icon name="non-existent-icon-xyz" />);
		expect(container.firstChild).toBeNull();
	});
});
