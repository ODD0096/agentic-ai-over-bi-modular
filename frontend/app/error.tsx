// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { EmptyState } from '@/components/ui/EmptyState';

const RouteError = ({ retry }: { retry: () => void }) => (
	<EmptyState
		variant="inline"
		title="This page couldn?t load"
		action={{ label: 'Try again', onClick: retry }}
	/>
);

export default RouteError;
