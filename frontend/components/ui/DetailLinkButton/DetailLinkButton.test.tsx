// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { DetailLinkButton } from './DetailLinkButton';

describe('components/ui/DetailLinkButton', () => {
	it('renders button when count > 0 and handles click', async () => {
		const onClick = vi.fn();
		render(<DetailLinkButton count={5} onClick={onClick} label="View 5 items" />);
		const button = screen.getByRole('button', { name: 'View 5 items' });
		expect(button).toBeInTheDocument();
		await userEvent.click(button);
		expect(onClick).toHaveBeenCalledTimes(1);
	});

	it('renders nothing when count is 0', () => {
		const { container } = render(
			<DetailLinkButton count={0} onClick={() => {}} label="View items" />,
		);
		expect(container.firstChild).toBeNull();
	});
});
