// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ColumnChart } from './ColumnChart';

describe('components/charts/ColumnChart', () => {
	const sampleData = [
		{ x: 'Q1', value: 200 },
		{ x: 'Q2', value: 350 },
		{ x: 'Q3', value: -80 },
		{ x: 'Q4', value: 410 },
	];

	it('renders the right number of marks for given data', () => {
		render(<ColumnChart data={sampleData} />);
		const marks = screen.getAllByTestId('chart-mark');
		expect(marks).toHaveLength(4);
	});

	it('renders empty state when data is empty', () => {
		render(<ColumnChart data={[]} />);
		expect(screen.getByText('No chart data available')).toBeInTheDocument();
	});

	it('renders negative values with red color', () => {
		render(<ColumnChart data={sampleData} />);
		const marks = screen.getAllByTestId('chart-mark');
		const negativeMark = marks[2];
		expect(negativeMark).toHaveAttribute('data-value', '-80');
		expect(negativeMark.style.backgroundColor).toContain('--ff-bad-fill');
	});

	it('preserves left-to-right geometry under RTL', () => {
		render(<ColumnChart data={sampleData} />);
		const chart = screen.getByTestId('column-chart');
		expect(chart).toHaveAttribute('dir', 'ltr');
	});
});
