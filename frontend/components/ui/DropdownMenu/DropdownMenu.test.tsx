// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import {
	DropdownMenu,
	DropdownMenuTrigger,
	DropdownMenuContent,
	DropdownMenuItem,
} from './DropdownMenu';

describe('components/ui/DropdownMenu', () => {
	it('opens dropdown and triggers item click', async () => {
		const onItemClick = vi.fn();
		render(
			<DropdownMenu>
				<DropdownMenuTrigger asChild>
					<button type="button">Options</button>
				</DropdownMenuTrigger>
				<DropdownMenuContent>
					<DropdownMenuItem onClick={onItemClick}>Action Item</DropdownMenuItem>
				</DropdownMenuContent>
			</DropdownMenu>,
		);

		const trigger = screen.getByRole('button', { name: 'Options' });
		await userEvent.click(trigger);
		const item = await screen.findByText('Action Item');
		expect(item).toBeInTheDocument();
		await userEvent.click(item);
		expect(onItemClick).toHaveBeenCalledTimes(1);
	});
});
