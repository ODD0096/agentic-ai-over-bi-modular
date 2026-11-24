// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Toast } from '@/components/ui/Toast';
import { ModuleTheme } from './ModuleTheme';

describe('dashboard module theme', () => {
	it('resolves a portaled toast in the active module and cleans up on navigation', () => {
		const view = (module: string) => (
			<ModuleTheme module={module}>
				<Toast open message="Saved" onClose={() => {}} />
			</ModuleTheme>
		);
		const { rerender, unmount } = render(view('credit_risk'));
		expect(screen.getByRole('status').closest('[data-module]')).toHaveAttribute(
			'data-module',
			'credit_risk',
		);
		rerender(view('budgeting_fpa'));
		expect(document.querySelector('[data-module="credit_risk"]')).toBeNull();
		expect(screen.getByRole('status').closest('[data-module]')).toHaveAttribute(
			'data-module',
			'budgeting_fpa',
		);
		unmount();
		expect(document.querySelector('[data-module]')).toBeNull();
	});
});
