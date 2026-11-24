// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { TagInput } from './TagInput';
import { TooltipProvider } from '@/components/ui/Tooltip';

describe('components/ui/TagInput', () => {
	it('renders existing tags', () => {
		render(
			<TooltipProvider>
				<TagInput value={['tag1', 'tag2']} onChange={() => {}} />
			</TooltipProvider>,
		);
		expect(screen.getByText('tag1')).toBeInTheDocument();
		expect(screen.getByText('tag2')).toBeInTheDocument();
	});

	it('commits a new tag on Enter key', async () => {
		const onChange = vi.fn();
		render(
			<TooltipProvider>
				<TagInput value={[]} onChange={onChange} placeholder="Add tag" />
			</TooltipProvider>,
		);
		const input = screen.getByPlaceholderText('Add tag');
		await userEvent.type(input, 'newtag{enter}');
		expect(onChange).toHaveBeenCalledWith(['newtag']);
	});
});
