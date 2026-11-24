// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { CertificationBadge } from './CertificationBadge';
import { CertificationStatus } from '@/enums/certification';

describe('components/ui/CertificationBadge', () => {
	it('renders certified badge with text', () => {
		render(<CertificationBadge status={CertificationStatus.Certified} />);
		expect(screen.getByText('Certified')).toBeInTheDocument();
	});

	it('renders iconOnly badge with accessible img role and label', () => {
		render(<CertificationBadge status={CertificationStatus.Pending} iconOnly />);
		const badge = screen.getByRole('img', { name: 'Pending Approval' });
		expect(badge).toBeInTheDocument();
	});
});
