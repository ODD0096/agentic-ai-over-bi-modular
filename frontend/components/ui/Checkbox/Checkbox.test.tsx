// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { Checkbox } from './Checkbox';

describe('components/ui/Checkbox', () => {
	it('renders with label and responds to change', async () => {
		const onChange = vi.fn();
		render(<Checkbox label="Accept terms" onChange={onChange} />);
		const checkbox = screen.getByRole('checkbox', { name: 'Accept terms' });
		expect(checkbox).not.toBeChecked();

		await userEvent.click(checkbox);
		expect(onChange).toHaveBeenCalledTimes(1);
	});

	it('handles disabled state', () => {
		render(<Checkbox label="Disabled option" disabled />);
		const checkbox = screen.getByRole('checkbox', { name: 'Disabled option' });
		expect(checkbox).toBeDisabled();
	});
});
