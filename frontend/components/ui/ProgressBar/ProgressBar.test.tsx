// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ProgressBar } from './ProgressBar';

describe('components/ui/ProgressBar', () => {
	it('renders determinate progress with aria attributes', () => {
		render(<ProgressBar value={45} label="Syncing" showValue />);
		const bar = screen.getByRole('progressbar');
		expect(bar).toHaveAttribute('aria-valuenow', '45');
		expect(bar).toHaveAttribute('aria-valuemin', '0');
		expect(bar).toHaveAttribute('aria-valuemax', '100');
		expect(screen.getByText('Syncing')).toBeInTheDocument();
		expect(screen.getByText('45%')).toBeInTheDocument();
	});

	it('renders indeterminate progress', () => {
		render(<ProgressBar kind="indeterminate" aria-label="Loading files" />);
		const bar = screen.getByRole('progressbar', { name: 'Loading files' });
		expect(bar).not.toHaveAttribute('aria-valuenow');
	});
});
