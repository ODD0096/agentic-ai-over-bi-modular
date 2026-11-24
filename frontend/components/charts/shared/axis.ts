// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { num } from './scales';

export type Fmt =
	| 'number'
	| 'money'
	| 'money2'
	| 'pct'
	| 'pct2'
	| 'number1'
	| 'number2'
	| 'date'
	| 'text';

let MONEY = '$';
export function setMoneySymbol(symbol: string | null | undefined) {
	MONEY = symbol || '$';
}

export function fmt(v: unknown, f: Fmt = 'number'): string {
	if (f === 'text') return v === null || v === undefined ? '—' : String(v);
	if (f === 'date') return v ? String(v) : '—';
	const x = num(v);
	if (x === null) return '—';
	const a = Math.abs(x);
	const sign = x < 0 ? '−' : '';
	switch (f) {
		case 'money': {
			if (a >= 1e9) return `${sign}${MONEY}${(a / 1e9).toFixed(2)}B`;
			if (a >= 1e6)
				return `${sign}${MONEY}${a / 1e6 >= 10 ? (a / 1e6).toFixed(1) : (a / 1e6).toFixed(2)}M`;
			if (a >= 1e3) return `${sign}${MONEY}${(a / 1e3).toFixed(1)}K`;
			return `${sign}${MONEY}${a.toFixed(2)}`;
		}
		case 'money2':
			return `${sign}${MONEY}${a.toLocaleString('en', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
		case 'pct':
			return `${sign}${(a * 100).toFixed(1)}%`;
		case 'pct2':
			return `${sign}${(a * 100).toFixed(2)}%`;
		case 'number1':
			return `${sign}${a.toLocaleString('en', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}`;
		case 'number2':
			return `${sign}${a.toLocaleString('en', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
		default:
			return `${sign}${a >= 1e6 ? `${(a / 1e6).toFixed(1)}M` : a >= 1e3 ? `${(a / 1e3).toFixed(1)}K` : a.toLocaleString('en')}`;
	}
}

export function axisLabels(ticks: number[], _step: number, f: Fmt): string[] {
	return ticks.map((t) => fmt(t, f));
}
