// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { BarChart } from './BarChart';

describe('components/charts/BarChart', () => {
	const sampleData = [
		{ label: 'Americas', value: 500 },
		{ label: 'EMEA', value: 350 },
		{ label: 'APAC', value: -120 },
	];

	it('renders the right number of marks for given data', () => {
		render(<BarChart data={sampleData} />);
		const marks = screen.getAllByTestId('chart-mark');
		expect(marks).toHaveLength(3);
	});

	it('renders empty state when data is empty', () => {
		render(<BarChart data={[]} />);
		expect(screen.getByText('No chart data available')).toBeInTheDocument();
	});

	it('renders negative values with negative color', () => {
		render(<BarChart data={sampleData} />);
		const marks = screen.getAllByTestId('chart-mark');
		const negativeMark = marks[2];
		expect(negativeMark).toHaveAttribute('data-value', '-120');
		expect(negativeMark.style.backgroundColor).toContain('--ff-bad-fill');
	});

	it('preserves left-to-right geometry under RTL', () => {
		render(<BarChart data={sampleData} />);
		const chart = screen.getByTestId('bar-chart');
		expect(chart).toHaveAttribute('dir', 'ltr');
	});
});
