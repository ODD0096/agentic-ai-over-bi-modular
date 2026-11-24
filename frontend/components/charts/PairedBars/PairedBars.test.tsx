// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { PairedBars } from './PairedBars';

describe('components/charts/PairedBars', () => {
	const sampleData = [
		{ label: 'Engineering', actual: 450, budget: 400 },
		{ label: 'Marketing', actual: -50, budget: 120 },
	];

	it('renders the right number of marks for given data (2 per row)', () => {
		render(<PairedBars data={sampleData} />);
		const marks = screen.getAllByTestId('chart-mark');
		expect(marks).toHaveLength(4);
	});

	it('renders empty state when data is empty', () => {
		render(<PairedBars data={[]} />);
		expect(screen.getByText('No chart data available')).toBeInTheDocument();
	});

	it('renders negative values with negative fill color', () => {
		render(<PairedBars data={sampleData} />);
		const marks = screen.getAllByTestId('chart-mark');
		// Marketing actual is -50
		const negativeMark = marks[2];
		expect(negativeMark).toHaveAttribute('data-value', '-50');
		expect(negativeMark.style.backgroundColor).toContain('--ff-bad-fill');
	});

	it('preserves left-to-right geometry under RTL', () => {
		render(<PairedBars data={sampleData} />);
		const chart = screen.getByTestId('paired-bars-chart');
		expect(chart).toHaveAttribute('dir', 'ltr');
	});
});
