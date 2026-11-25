// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Skeleton, SkeletonCard } from './Skeleton';

describe('components/ui/Skeleton', () => {
	it('renders with pulse and aria-hidden', () => {
		const { container } = render(<Skeleton className="h-4 w-32" />);
		const el = container.firstChild as HTMLElement;
		expect(el).toBeInTheDocument();
		expect(el).toHaveAttribute('aria-hidden', 'true');
	});

	it('renders circle variant with rounded-full', () => {
		const { container } = render(<Skeleton variant="circle" className="h-8 w-8" />);
		const el = container.firstChild as HTMLElement;
		expect(el).toHaveClass('rounded-full');
	});

	it('renders SkeletonCard with specified rows', () => {
		const { container } = render(<SkeletonCard rows={4} />);
		expect(container.firstChild).toBeInTheDocument();
	});
});
