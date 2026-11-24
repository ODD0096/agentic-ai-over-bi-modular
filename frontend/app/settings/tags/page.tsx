// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { Suspense } from 'react';
import { TagsScreen, TagsScreenSkeleton } from '@features/tags';

/** `useSearchParams` (the open tag is `?focus=`) has to sit under a Suspense boundary, or the route cannot be prerendered. */
export default function TagsSettingsPage() {
	return (
		<Suspense fallback={<TagsScreenSkeleton />}>
			<TagsScreen />
		</Suspense>
	);
}
