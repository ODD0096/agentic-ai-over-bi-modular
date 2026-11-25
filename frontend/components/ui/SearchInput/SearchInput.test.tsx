// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { SearchInput } from './SearchInput';

describe('components/ui/SearchInput', () => {
	it('handles typing and value changes', async () => {
		const onChange = vi.fn();
		render(<SearchInput value="test" onChange={onChange} placeholder="Search records" />);
		const input = screen.getByPlaceholderText('Search records');
		expect(input).toHaveValue('test');
		await userEvent.type(input, 's');
		expect(onChange).toHaveBeenCalled();
	});

	it('clears text on clear button click', async () => {
		const onChange = vi.fn();
		render(<SearchInput value="query" onChange={onChange} />);
		const clearBtn = screen.getByRole('button', { name: 'Clear search' });
		await userEvent.click(clearBtn);
		expect(onChange).toHaveBeenCalledWith('');
	});
});
