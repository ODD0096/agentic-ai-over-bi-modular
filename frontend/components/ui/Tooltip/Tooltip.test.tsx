// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Tooltip, TooltipProvider } from './Tooltip';

describe('components/ui/Tooltip', () => {
	it('renders children within TooltipProvider', () => {
		render(
			<TooltipProvider>
				<Tooltip content="Tooltip details">
					<button type="button">Hover trigger</button>
				</Tooltip>
			</TooltipProvider>,
		);
		expect(screen.getByRole('button', { name: 'Hover trigger' })).toBeInTheDocument();
	});
});
