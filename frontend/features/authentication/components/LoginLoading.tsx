// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { SkeletonBlock } from '@/common/Skeleton';
import { SkeletonVariant } from '@/enums/skeleton';

export const LoginLoading = () => (
	<div
		className="w-full max-w-sm space-y-4 py-6"
		role="status"
		aria-label="Loading sign-in options"
	>
		<SkeletonBlock variant={SkeletonVariant.RECTANGLE} className="h-10 w-full" />
		<SkeletonBlock variant={SkeletonVariant.RECTANGLE} className="h-10 w-full" />
		<SkeletonBlock className="mx-auto h-3 w-1/3" />
	</div>
);
