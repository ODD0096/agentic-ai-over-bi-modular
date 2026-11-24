// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { PropertyRow } from './PropertyRow';

describe('components/ui/PropertyRow', () => {
	it('renders label and value', () => {
		render(<PropertyRow label="Database URL" value="postgres://localhost:5432" monospace />);
		expect(screen.getByText('Database URL')).toBeInTheDocument();
		expect(screen.getByText('postgres://localhost:5432')).toBeInTheDocument();
	});

	it('renders fallback when value is empty', () => {
		render(<PropertyRow label="Notes" value="" />);
		expect(screen.getByText('Notes')).toBeInTheDocument();
		expect(screen.getByText('—')).toBeInTheDocument();
	});
});
