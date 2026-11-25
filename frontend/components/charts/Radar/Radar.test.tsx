// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Radar } from './Radar';

describe('components/charts/Radar', () => {
	const sampleData = [
		{ label: 'Revenue', value: 85 },
		{ label: 'Margin', value: 70 },
		{ label: 'EBITDA', value: -20 },
		{ label: 'Cash Flow', value: 60 },
	];

	it('renders the right number of marks for given data', () => {
		render(<Radar data={sampleData} />);
		const marks = screen.getAllByTestId('chart-mark');
		expect(marks).toHaveLength(4);
	});

	it('renders empty state when data is empty', () => {
		render(<Radar data={[]} />);
		expect(screen.getByText('No chart data available')).toBeInTheDocument();
	});

	it('renders negative values with red color', () => {
		render(<Radar data={sampleData} />);
		const marks = screen.getAllByTestId('chart-mark');
		const negativeMark = marks[2];
		expect(negativeMark).toHaveAttribute('data-value', '-20');
		expect(negativeMark.style.fill).toContain('--ff-bad-fill');
	});

	it('preserves left-to-right geometry under RTL', () => {
		render(<Radar data={sampleData} />);
		const chart = screen.getByTestId('radar-chart');
		expect(chart).toHaveAttribute('dir', 'ltr');
	});
});
