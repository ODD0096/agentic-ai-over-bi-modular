// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { FileUpload } from './FileUpload';

describe('components/ui/FileUpload', () => {
	it('renders file upload dropzone', () => {
		render(<FileUpload value={null} onChange={() => {}} accept=".csv,.json" />);
		expect(screen.getByText(/drag and drop/i)).toBeInTheDocument();
	});
});
