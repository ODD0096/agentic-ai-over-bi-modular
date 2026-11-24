// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { Label } from './Label';
import { TooltipProvider } from '@/components/ui/Tooltip';

describe('components/ui/Label', () => {
	it('renders read-only label', () => {
		render(
			<TooltipProvider>
				<Label label="Finance" />
			</TooltipProvider>,
		);
		expect(screen.getByText('Finance')).toBeInTheDocument();
	});

	it('renders clickable label and handles click', async () => {
		const onClick = vi.fn();
		render(
			<TooltipProvider>
				<Label label="Clickable Tag" onClick={onClick} />
			</TooltipProvider>,
		);
		const btn = screen.getByRole('button', { name: 'Clickable Tag' });
		await userEvent.click(btn);
		expect(onClick).toHaveBeenCalledTimes(1);
	});

	it('renders removable label and handles remove button click', async () => {
		const onRemove = vi.fn();
		render(
			<TooltipProvider>
				<Label label="Removable Tag" onRemove={onRemove} />
			</TooltipProvider>,
		);
		expect(screen.getByText('Removable Tag')).toBeInTheDocument();
		const removeBtn = screen.getByRole('button', { name: 'Remove' });
		await userEvent.click(removeBtn);
		expect(onRemove).toHaveBeenCalledTimes(1);
	});
});
