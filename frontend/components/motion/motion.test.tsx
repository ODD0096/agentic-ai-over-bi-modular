// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { RouteSkeleton } from './RouteSkeleton';
import { PopupMotion } from './PopupMotion';

describe('components/motion', () => {
	it('RouteSkeleton renders with loading accessibility label', () => {
		render(<RouteSkeleton />);
		expect(screen.getByLabelText('Loading')).toBeInTheDocument();
		expect(screen.getByLabelText('Loading')).toHaveAttribute('aria-busy', 'true');
	});

	it('PopupMotion mounts and cleans up listeners', () => {
		const addEventListenerSpy = vi.spyOn(window, 'addEventListener');
		const removeEventListenerSpy = vi.spyOn(window, 'removeEventListener');

		const { unmount } = render(<PopupMotion />);
		expect(addEventListenerSpy).toHaveBeenCalledWith('pointerdown', expect.any(Function), true);

		unmount();
		expect(removeEventListenerSpy).toHaveBeenCalledWith(
			'pointerdown',
			expect.any(Function),
			true,
		);

		addEventListenerSpy.mockRestore();
		removeEventListenerSpy.mockRestore();
	});
});
