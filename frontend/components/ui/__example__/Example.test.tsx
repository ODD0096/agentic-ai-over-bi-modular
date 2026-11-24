// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import userEvent from '@testing-library/user-event';
import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { renderWithProviders } from '@/test/renderWithProviders';
import { Example } from './Example';

describe('Example', () => {
	it('renders its label and counts clicks', async () => {
		renderWithProviders(<Example label="Clicks" />);
		const button = screen.getByRole('button', { name: 'Clicks: 0' });
		await userEvent.click(button);
		expect(button).toHaveTextContent('Clicks: 1');
	});
});
