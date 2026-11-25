// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { Popover } from './Popover';

describe('components/ui/Popover', () => {
	it('opens panel on trigger click and renders children', async () => {
		render(
			<Popover trigger={({ toggle }) => <button onClick={toggle}>Toggle</button>}>
				{() => <div>Panel content</div>}
			</Popover>,
		);

		expect(screen.queryByText('Panel content')).not.toBeInTheDocument();
		await userEvent.click(screen.getByRole('button', { name: 'Toggle' }));
		expect(screen.getByText('Panel content')).toBeInTheDocument();
	});
});
