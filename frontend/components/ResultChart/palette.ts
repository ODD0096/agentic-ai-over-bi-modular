// SPDX-FileCopyrightText: Copyright (c) 2025-2026, NVIDIA CORPORATION & AFFILIATES. All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { ChartColor } from './types';

/** Named series colors. The first is the brand token; the rest are theme-stable hexes. */
export const PALETTE: Record<ChartColor, string> = {
	green: 'var(--chart-c1, var(--color-brand))',
	blue: 'var(--chart-c2, #4f9ff0)',
	amber: 'var(--chart-c3, #e8b500)',
	red: 'var(--chart-c4, #e5484d)',
	neutral: 'var(--chart-c5, var(--result-chart-neutral, #8c8c95))',
};

/** Default color assignment order when a series omits an explicit color. */
export const CYCLE: ChartColor[] = ['green', 'blue', 'amber', 'red', 'neutral'];

/** The accent line of a line chart: the yellow of the design system (product owner, 19 Nov 2026), whatever colour
    the spec names; further series keep theirs. */
export const ACCENT_LINE = 'var(--chart-accent-line, #f2c81d)';

/** Diverging colors for delta charts; gain/loss is also encoded by bar direction. */
export const GAIN = PALETTE.green;
export const LOSS = PALETTE.red;

/** Resolve the color for series `index`, honoring its explicit color or cycling. */
export function seriesColor(color: ChartColor | undefined, index: number): string {
	return PALETTE[color ?? CYCLE[index % CYCLE.length]];
}
