// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Breadcrumbs } from './Breadcrumbs';

describe('components/layout', () => {
	it('renders Breadcrumbs trail', () => {
		const items = [
			{ label: 'Home', href: '/home' },
			{ label: 'Data Model', href: '/data-model' },
			{ label: 'Tables' },
		];
		render(<Breadcrumbs items={items} />);
		expect(screen.getByText('Home')).toBeInTheDocument();
		expect(screen.getByText('Data Model')).toBeInTheDocument();
		expect(screen.getByText('Tables')).toBeInTheDocument();
	});
});
