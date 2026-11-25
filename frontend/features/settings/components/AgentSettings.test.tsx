// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { NextIntlClientProvider } from 'next-intl';
import { describe, expect, it, vi } from 'vitest';
import { loadMessages } from '@core/i18n/messages';
import { sqlQueryTimeoutService, visualizationService } from '@core/services/settings';
import { AgentSettings } from './AgentSettings';

vi.mock('@core/services/settings', () => ({
	sqlQueryTimeoutService: { set: vi.fn() },
	visualizationService: { setEnabled: vi.fn() },
}));

const renderSettings = async (canEdit: boolean) => {
	const messages = await loadMessages('en');
	return render(
		<NextIntlClientProvider locale="en" messages={messages} timeZone="UTC">
			<QueryClientProvider client={new QueryClient()}>
				<AgentSettings
					initialSettings={{ visualization: false, timeoutSeconds: 45 }}
					canEdit={canEdit}
				/>
			</QueryClientProvider>
		</NextIntlClientProvider>,
	);
};

describe('Agent Settings', () => {
	it('shows the server values with disabled controls for read-only admins', async () => {
		await renderSettings(false);
		expect(screen.getByRole('switch', { name: 'Visualize SQL Results' })).toBeDisabled();
		expect(screen.getByRole('switch')).not.toBeChecked();
		expect(screen.getByRole('spinbutton', { name: 'SQL Query Timeout' })).toHaveValue(45);
		expect(screen.getByRole('spinbutton')).toBeDisabled();
	});

	it('saves a valid timeout and displays the value returned by the server', async () => {
		vi.mocked(sqlQueryTimeoutService.set).mockResolvedValue({ seconds: 55 });
		await renderSettings(true);
		const user = userEvent.setup();
		const input = screen.getByRole('spinbutton');
		await user.clear(input);
		expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
		await user.type(input, '60');
		await user.click(screen.getByRole('button', { name: 'Save' }));
		expect(sqlQueryTimeoutService.set).toHaveBeenCalledWith(60);
		await waitFor(() => expect(input).toHaveValue(55));
	});

	it('restores the saved switch value after a failed optimistic update', async () => {
		vi.mocked(visualizationService.setEnabled).mockRejectedValue(new Error('Update failed'));
		await renderSettings(true);
		const toggle = screen.getByRole('switch');
		await userEvent.click(toggle);
		expect(await screen.findByText('Update failed')).toBeVisible();
		expect(toggle).not.toBeChecked();
	});
});
