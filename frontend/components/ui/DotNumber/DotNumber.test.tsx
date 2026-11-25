// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { DotNumber, DotOrText, canDot } from './DotNumber';

describe('components/ui/DotNumber', () => {
	it('DotNumber renders SVG dots with visually hidden text', () => {
		render(<DotNumber value="42%" size={28} />);
		expect(screen.getByText('42%')).toBeInTheDocument();
	});

	it('DotOrText renders DotNumber for eligible text and plain text for ineligible characters', () => {
		const { rerender } = render(<DotOrText value="123" />);
		expect(screen.getByText('123')).toBeInTheDocument();

		rerender(<DotOrText value="unsupported-text" />);
		expect(screen.getByText('unsupported-text')).toBeInTheDocument();
	});

	it('canDot verifies supported glyphs', () => {
		expect(canDot('123.45%')).toBe(true);
		expect(canDot('Unknown')).toBe(false);
	});
});
