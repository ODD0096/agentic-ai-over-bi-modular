// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from './Card';

describe('components/ui/Card', () => {
	it('renders card subcomponents together', () => {
		render(
			<Card>
				<CardHeader>
					<CardTitle>Overview</CardTitle>
					<CardDescription>Monthly statistics</CardDescription>
				</CardHeader>
				<CardContent>Body details</CardContent>
				<CardFooter>Footer info</CardFooter>
			</Card>,
		);

		expect(screen.getByRole('heading', { name: 'Overview' })).toBeInTheDocument();
		expect(screen.getByText('Monthly statistics')).toBeInTheDocument();
		expect(screen.getByText('Body details')).toBeInTheDocument();
		expect(screen.getByText('Footer info')).toBeInTheDocument();
	});
});
