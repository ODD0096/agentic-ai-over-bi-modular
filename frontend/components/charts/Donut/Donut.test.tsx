// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Donut } from './Donut';

describe('components/charts/Donut', () => {
	const sampleData = [
		{ label: 'Cloud', value: 400 },
		{ label: 'Hardware', value: 300 },
		{ label: 'Services', value: 150 },
	];

	it('renders the right number of marks for given data', () => {
		render(<Donut data={sampleData} />);
		const marks = screen.getAllByTestId('chart-mark');
		expect(marks).toHaveLength(3);
	});

	it('renders empty state when data is empty', () => {
		render(<Donut data={[]} />);
		expect(screen.getByText('No chart data available')).toBeInTheDocument();
	});

	it('renders negative values styled with negative color', () => {
		const dataWithNeg = [{ label: 'Returns', value: -50 }];
		render(<Donut data={dataWithNeg} />);
		const marks = screen.getAllByTestId('chart-mark');
		expect(marks[0].getAttribute('stroke')).toContain('--ff-bad-fill');
	});

	it('preserves left-to-right geometry under RTL', () => {
		render(<Donut data={sampleData} />);
		const chart = screen.getByTestId('donut-chart');
		expect(chart).toHaveAttribute('dir', 'ltr');
	});
});
