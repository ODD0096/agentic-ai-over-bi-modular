// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { RankedList } from './RankedList';

describe('components/charts/RankedList', () => {
	const sampleData = [
		{ rank: 1, label: 'North America', value: 540 },
		{ rank: 2, label: 'EMEA', value: 380 },
		{ rank: 3, label: 'APAC', value: -120 },
		{ rank: 4, label: 'LATAM', value: 90 },
	];

	it('renders the right number of marks for given data', () => {
		render(<RankedList data={sampleData} />);
		const marks = screen.getAllByTestId('chart-mark');
		expect(marks).toHaveLength(4);
	});

	it('renders empty state when data is empty', () => {
		render(<RankedList data={[]} />);
		expect(screen.getByText('No chart data available')).toBeInTheDocument();
	});

	it('renders negative values with red color', () => {
		render(<RankedList data={sampleData} />);
		const marks = screen.getAllByTestId('chart-mark');
		const negativeMark = marks[2];
		expect(negativeMark).toHaveAttribute('data-value', '-120');
		expect(negativeMark.style.backgroundColor).toContain('--ff-bad-fill');
	});

	it('preserves left-to-right geometry under RTL', () => {
		render(<RankedList data={sampleData} />);
		const chart = screen.getByTestId('ranked-list');
		expect(chart).toHaveAttribute('dir', 'ltr');
	});
});
