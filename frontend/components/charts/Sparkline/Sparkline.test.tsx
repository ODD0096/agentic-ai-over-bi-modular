// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Sparkline } from './Sparkline';

describe('components/charts/Sparkline', () => {
	const sampleData = [10, 15, 8, 22, -5];

	it('renders the right number of marks for given data', () => {
		render(<Sparkline data={sampleData} />);
		const marks = screen.getAllByTestId('chart-mark');
		expect(marks).toHaveLength(5);
	});

	it('renders empty fallback when data is empty', () => {
		render(<Sparkline data={[]} />);
		expect(screen.getByText('—')).toBeInTheDocument();
	});

	it('renders negative last value with negative color', () => {
		render(<Sparkline data={sampleData} />);
		const marks = screen.getAllByTestId('chart-mark');
		const lastMark = marks[4];
		expect(lastMark).toHaveAttribute('data-value', '-5');
		expect(lastMark.getAttribute('fill')).toContain('--ff-bad-fill');
	});

	it('preserves left-to-right geometry under RTL', () => {
		render(<Sparkline data={sampleData} />);
		const chart = screen.getByTestId('sparkline');
		expect(chart).toHaveAttribute('dir', 'ltr');
	});
});
