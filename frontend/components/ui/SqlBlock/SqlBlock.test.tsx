// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { SqlBlock, SqlEditor } from './SqlBlock';

describe('components/ui/SqlBlock', () => {
	it('renders SqlBlock with code text', () => {
		render(<SqlBlock sql="SELECT * FROM users;" label="Query" />);
		expect(screen.getByText('Query')).toBeInTheDocument();
		expect(screen.getByText('SELECT * FROM users;')).toBeInTheDocument();
	});

	it('renders SqlEditor with textarea', () => {
		render(<SqlEditor value="SELECT 1;" onChange={() => {}} />);
		const textarea = screen.getByRole('textbox');
		expect(textarea).toHaveValue('SELECT 1;');
	});
});
