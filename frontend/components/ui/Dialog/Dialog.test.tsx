// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from './Dialog';

describe('components/ui/Dialog', () => {
	it('renders dialog content when open', () => {
		render(
			<Dialog open>
				<DialogContent>
					<DialogHeader>
						<DialogTitle>Confirm Action</DialogTitle>
						<DialogDescription>Are you sure you want to proceed?</DialogDescription>
					</DialogHeader>
				</DialogContent>
			</Dialog>,
		);
		expect(screen.getByRole('dialog')).toBeInTheDocument();
		expect(screen.getByText('Confirm Action')).toBeInTheDocument();
		expect(screen.getByText('Are you sure you want to proceed?')).toBeInTheDocument();
	});
});
