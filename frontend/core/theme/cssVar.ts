/*
 * SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
 * All rights reserved.
 * SPDX-License-Identifier: Apache-2.0
 */

/**
 * Returns a CSS variable expression: `cssVar('--ff-series-1')` -> `'var(--ff-series-1)'`.
 * Accepts an optional fallback: `cssVar('--ff-accent', '#f2dc3b')` -> `'var(--ff-accent, #f2dc3b)'`.
 *
 * For new TypeScript readers (e.g. charts, canvas).
 */
export function cssVar(name: string, fallback?: string): string {
	const varName = name.startsWith('--') ? name : `--${name}`;
	return fallback !== undefined ? `var(${varName}, ${fallback})` : `var(${varName})`;
}
