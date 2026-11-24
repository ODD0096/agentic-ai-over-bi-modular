// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { Button } from './Button';
import { SelectButton } from './SelectButton';

describe('components/ui/Button', () => {
	it('renders with children and responds to click', async () => {
		const onClick = vi.fn();
		render(<Button onClick={onClick}>Click me</Button>);
		const button = screen.getByRole('button', { name: 'Click me' });
		expect(button).toBeInTheDocument();
		await userEvent.click(button);
		expect(onClick).toHaveBeenCalledTimes(1);
	});

	it('renders variants and sizes', () => {
		const { rerender } = render(<Button variant="primary">Primary</Button>);
		expect(screen.getByRole('button')).toBeInTheDocument();

		rerender(
			<Button variant="secondary" size="sm">
				Secondary Small
			</Button>,
		);
		expect(screen.getByRole('button')).toBeInTheDocument();

		rerender(
			<Button variant="outline" size="lg">
				Outline Large
			</Button>,
		);
		expect(screen.getByRole('button')).toBeInTheDocument();
	});

	it('supports disabled and loading states', async () => {
		const onClick = vi.fn();
		const { rerender } = render(
			<Button disabled onClick={onClick}>
				Disabled
			</Button>,
		);
		const button = screen.getByRole('button', { name: 'Disabled' });
		expect(button).toBeDisabled();
		await userEvent.click(button);
		expect(onClick).not.toHaveBeenCalled();

		rerender(
			<Button loading onClick={onClick}>
				Loading
			</Button>,
		);
		const loadingBtn = screen.getByRole('button', { name: 'Loading' });
		expect(loadingBtn).toBeDisabled();
		expect(loadingBtn).toHaveAttribute('aria-busy', 'true');
	});

	it('supports legacy theme prop', () => {
		render(<Button theme="danger">Danger Action</Button>);
		expect(screen.getByRole('button', { name: 'Danger Action' })).toBeInTheDocument();
	});
});

it('keeps the selected two-line row layout and accessible pressed state', () => {
	render(
		<SelectButton theme="list-item-two-line" selected>
			Budget
		</SelectButton>,
	);
	expect(screen.getByRole('button', { name: 'Budget', pressed: true })).toHaveClass(
		'flex-col',
		'items-stretch',
		'pr-8',
	);
});
