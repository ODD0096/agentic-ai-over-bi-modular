// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { cssVar } from '@/core/theme/cssVar';

/**
 * Series colors reading the CSS variables through cssVar with theme-token defaults.
 * Ink carries the data; accent marks lead series; followed by calm, distinct hues.
 */
export const PALETTE = [
	cssVar('--chart-1', cssVar('--ff-series-1', 'var(--ff-accent)')),
	cssVar('--chart-2', cssVar('--ff-series-2', 'var(--ff-ink-series, #1c1c1f)')),
	cssVar('--chart-3', cssVar('--ff-series-3', '#f08fb0')),
	cssVar('--chart-4', cssVar('--ff-series-4', '#6f9e14')),
	cssVar('--chart-5', cssVar('--ff-series-5', '#a1a1aa')),
	cssVar('--chart-6', cssVar('--ff-series-6', '#a9abb2')),
	cssVar('--chart-7', cssVar('--ff-series-7', '#0e7490')),
	cssVar('--chart-8', cssVar('--ff-series-8', '#d97706')),
];

export const NEGATIVE_COLOR = cssVar('--ff-bad-fill', '#ef4444');
export const POSITIVE_COLOR = cssVar('--ff-good-fill', '#10b981');
