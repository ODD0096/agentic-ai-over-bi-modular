// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { Toast } from './Toast';

describe('components/ui/Toast', () => {
	it('renders message when open and dismisses on close button click', async () => {
		const onClose = vi.fn();
		render(
			<Toast
				open
				message="Profile updated successfully"
				variant="success"
				onClose={onClose}
			/>,
		);

		expect(screen.getByText('Profile updated successfully')).toBeInTheDocument();
		const closeBtn = screen.getByRole('button', { name: 'Dismiss notification' });
		await userEvent.click(closeBtn);
		expect(onClose).toHaveBeenCalledTimes(1);
	});
});
