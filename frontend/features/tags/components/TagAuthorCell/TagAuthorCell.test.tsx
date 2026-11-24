// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { renderWithProviders } from '@test/renderWithProviders';
import { TagAuthorCell } from './TagAuthorCell';

describe('TagAuthorCell', () => {
	it('names the author and draws their initial', () => {
		renderWithProviders(<TagAuthorCell author={{ id: '1', name: 'Noor', email: 'n@x' }} />);
		expect(screen.getByText('Noor')).toBeInTheDocument();
		expect(screen.getByText('N')).toBeInTheDocument();
	});

	it('falls back to the email when the account has no name', () => {
		renderWithProviders(<TagAuthorCell author={{ id: '1', name: '', email: 'tarik@x' }} />);
		expect(screen.getByText('tarik@x')).toBeInTheDocument();
	});

	it('reads "Auto Generated" for a tag nobody recorded an author for, from the message catalogue', () => {
		renderWithProviders(<TagAuthorCell author={null} />);
		expect(screen.getByText('Auto Generated')).toBeInTheDocument();
	});
});
