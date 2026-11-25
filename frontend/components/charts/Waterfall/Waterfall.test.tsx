// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Waterfall } from './Waterfall';

describe('components/charts/Waterfall', () => {
	const sampleData = [
		{ step: 'Starting Cash', value: 1000, kind: 'start' as const },
		{ step: 'Sales Inflow', value: 400, kind: 'delta' as const },
		{ step: 'Operating Expense', value: -250, kind: 'delta' as const },
		{ step: 'Ending Cash', value: 1150, kind: 'end' as const },
	];

	it('renders the right number of marks for given data', () => {
		render(<Waterfall data={sampleData} />);
		const marks = screen.getAllByTestId('chart-mark');
		expect(marks).toHaveLength(4);
	});

	it('renders empty state when data is empty', () => {
		render(<Waterfall data={[]} />);
		expect(screen.getByText('No chart data available')).toBeInTheDocument();
	});

	it('renders negative values with red color', () => {
		render(<Waterfall data={sampleData} />);
		const marks = screen.getAllByTestId('chart-mark');
		const negativeMark = marks[2];
		expect(negativeMark).toHaveAttribute('data-value', '-250');
		expect(negativeMark.style.backgroundColor).toContain('--ff-bad-fill');
	});

	it('preserves left-to-right geometry under RTL', () => {
		render(<Waterfall data={sampleData} />);
		const chart = screen.getByTestId('waterfall-chart');
		expect(chart).toHaveAttribute('dir', 'ltr');
	});
});
