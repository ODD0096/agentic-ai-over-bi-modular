// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { LineChart } from './LineChart';

describe('components/charts/LineChart', () => {
	const sampleData = [
		{ x: 'Jan', revenue: 100 },
		{ x: 'Feb', revenue: 120 },
		{ x: 'Mar', revenue: -30 },
	];

	it('renders the right number of marks for given data', () => {
		render(<LineChart data={sampleData} series={['revenue']} />);
		const marks = screen.getAllByTestId('chart-mark');
		expect(marks).toHaveLength(3);
	});

	it('renders empty state when data is empty', () => {
		render(<LineChart data={[]} />);
		expect(screen.getByText('No chart data available')).toBeInTheDocument();
	});

	it('renders negative values with negative fill color', () => {
		render(<LineChart data={sampleData} series={['revenue']} />);
		const marks = screen.getAllByTestId('chart-mark');
		// The 3rd mark is negative (-30)
		const negativeMark = marks[2];
		expect(negativeMark).toHaveAttribute('data-value', '-30');
		expect(negativeMark.getAttribute('fill')).toContain('--ff-bad-fill');
	});

	it('enforces dir="ltr" on the wrapper for RTL Arabic geometry preservation', () => {
		render(<LineChart data={sampleData} series={['revenue']} />);
		const chartWrapper = screen.getByTestId('line-chart');
		expect(chartWrapper).toHaveAttribute('dir', 'ltr');
	});
});
