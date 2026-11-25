// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { Input } from './Input';

describe('components/ui/Input', () => {
	it('renders with placeholder and receives typed input', async () => {
		const onChange = vi.fn();
		render(<Input placeholder="Search items..." onChange={onChange} />);
		const input = screen.getByPlaceholderText('Search items...');
		expect(input).toBeInTheDocument();
		await userEvent.type(input, 'test input');
		expect(onChange).toHaveBeenCalled();
		expect(input).toHaveValue('test input');
	});

	it('handles disabled state', () => {
		render(<Input disabled placeholder="Disabled input" />);
		const input = screen.getByPlaceholderText('Disabled input');
		expect(input).toBeDisabled();
	});

	it('sets aria-invalid when error is present', () => {
		render(<Input error="Invalid format" placeholder="Error input" />);
		const input = screen.getByPlaceholderText('Error input');
		expect(input).toHaveAttribute('aria-invalid', 'true');
	});
});
