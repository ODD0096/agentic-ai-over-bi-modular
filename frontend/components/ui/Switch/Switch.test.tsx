// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { Switch } from './Switch';

describe('components/ui/Switch', () => {
	it('renders with switch role and aria-checked', async () => {
		const onCheckedChange = vi.fn();
		const { rerender } = render(
			<Switch checked={false} onCheckedChange={onCheckedChange} aria-label="Notifications" />,
		);
		const sw = screen.getByRole('switch', { name: 'Notifications' });
		expect(sw).toHaveAttribute('aria-checked', 'false');

		await userEvent.click(sw);
		expect(onCheckedChange).toHaveBeenCalledWith(true);

		rerender(
			<Switch checked={true} onCheckedChange={onCheckedChange} aria-label="Notifications" />,
		);
		expect(sw).toHaveAttribute('aria-checked', 'true');
	});

	it('supports disabled state and prevents click', async () => {
		const onCheckedChange = vi.fn();
		render(
			<Switch
				disabled
				checked={false}
				onCheckedChange={onCheckedChange}
				aria-label="Toggle"
			/>,
		);
		const sw = screen.getByRole('switch', { name: 'Toggle' });
		expect(sw).toHaveAttribute('aria-disabled', 'true');
		await userEvent.click(sw);
		expect(onCheckedChange).not.toHaveBeenCalled();
	});
});
