// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { Tabs, TabsList, TabsTrigger, TabsContent } from './Tabs';

describe('components/ui/Tabs', () => {
	it('switches tabs on trigger click', async () => {
		render(
			<Tabs defaultValue="account">
				<TabsList>
					<TabsTrigger value="account">Account</TabsTrigger>
					<TabsTrigger value="password">Password</TabsTrigger>
				</TabsList>
				<TabsContent value="account">Account Settings</TabsContent>
				<TabsContent value="password">Password Settings</TabsContent>
			</Tabs>,
		);

		expect(screen.getByText('Account Settings')).toBeInTheDocument();
		const passwordTab = screen.getByRole('tab', { name: 'Password' });
		await userEvent.click(passwordTab);
		expect(await screen.findByText('Password Settings')).toBeInTheDocument();
	});
});
