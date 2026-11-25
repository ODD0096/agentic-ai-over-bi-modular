// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

export const num = (v: unknown): number | null =>
	v === null || v === undefined || v === ''
		? null
		: Number.isFinite(Number(v))
			? Number(v)
			: null;

export const clamp = (val: number, min: number, max: number): number =>
	Math.min(Math.max(val, min), max);

export function niceTicks(lo: number, hi: number, count = 4) {
	if (lo === hi) return [lo];
	const span = hi - lo;
	const rawStep = span / count;
	const mag = Math.pow(10, Math.floor(Math.log10(rawStep)));
	const norm = rawStep / mag;
	let step: number;
	if (norm < 1.5) step = 1 * mag;
	else if (norm < 3) step = 2 * mag;
	else if (norm < 7) step = 5 * mag;
	else step = 10 * mag;

	const start = Math.floor(lo / step) * step;
	const end = Math.ceil(hi / step) * step;
	const ticks: number[] = [];
	for (let t = start; t <= end + step * 0.5; t += step) {
		ticks.push(Number(t.toFixed(6)));
	}
	return ticks;
}
