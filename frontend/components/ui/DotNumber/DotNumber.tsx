// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { cn } from '@/core/utils/cn';
import styles from './DotNumber.module.css';

/* A figure drawn in dots (a 5 × 7 dot matrix): every figure shown as a statistic — Home's large numbers, the KPI rows
   of the dashboards, counts on cards — is drawn this way (owner, 18 Nov 2026: "a must always when showing numbers as
   statistics, except in sentences"). Only the glyphs below are drawn; the figure stays the row's own value, kept as
   visually hidden text so screen readers, copy and tests read it as written. */

const G: Record<string, string[]> = {
	'0': ['01110', '10001', '10001', '10001', '10001', '10001', '01110'],
	'1': ['00100', '01100', '00100', '00100', '00100', '00100', '01110'],
	'2': ['01110', '10001', '00001', '00110', '01000', '10000', '11111'],
	'3': ['11110', '00001', '00001', '01110', '00001', '00001', '11110'],
	'4': ['00010', '00110', '01010', '10010', '11111', '00010', '00010'],
	'5': ['11111', '10000', '11110', '00001', '00001', '10001', '01110'],
	'6': ['00110', '01000', '10000', '11110', '10001', '10001', '01110'],
	'7': ['11111', '00001', '00010', '00100', '01000', '01000', '01000'],
	'8': ['01110', '10001', '10001', '01110', '10001', '10001', '01110'],
	'9': ['01110', '10001', '10001', '01111', '00001', '00010', '01100'],
	'-': ['00000', '00000', '00000', '01110', '00000', '00000', '00000'],
	'.': ['00000', '00000', '00000', '00000', '00000', '01100', '01100'],
	',': ['00000', '00000', '00000', '00000', '01100', '00100', '01000'],
	'%': ['11001', '11010', '00010', '00100', '01000', '01011', '10011'],
	'−': ['00000', '00000', '00000', '01110', '00000', '00000', '00000'],
	'+': ['00000', '00100', '00100', '11111', '00100', '00100', '00000'],
	$: ['00100', '01111', '10100', '01110', '00101', '11110', '00100'],
	'€': ['00111', '01000', '11110', '01000', '11110', '01000', '00111'],
	'£': ['00110', '01001', '01000', '11110', '01000', '01000', '11111'],
	'×': ['00000', '10001', '01010', '00100', '01010', '10001', '00000'],
	M: ['10001', '11011', '10101', '10101', '10001', '10001', '10001'],
	K: ['10001', '10010', '10100', '11000', '10100', '10010', '10001'],
	B: ['11110', '10001', '10001', '11110', '10001', '10001', '11110'],
	k: ['10000', '10000', '10010', '10100', '11000', '10100', '10010'],
	m: ['00000', '00000', '11010', '10101', '10101', '10001', '10001'],
	A: ['01110', '10001', '10001', '11111', '10001', '10001', '10001'],
	E: ['11111', '10000', '10000', '11110', '10000', '10000', '11111'],
	D: ['11110', '10001', '10001', '10001', '10001', '10001', '11110'],
	S: ['01111', '10000', '10000', '01110', '00001', '00001', '11110'],
	R: ['11110', '10001', '10001', '11110', '10100', '10010', '10001'],
};

const HIDDEN = {
	position: 'absolute',
	width: 1,
	height: 1,
	padding: 0,
	margin: -1,
	overflow: 'hidden',
	clip: 'rect(0 0 0 0)',
	whiteSpace: 'nowrap',
	border: 0,
} as const;

export const canDot = (text: string) => [...text].every((c) => c === ' ' || c in G);

export function DotOrText({
	value,
	size = 28,
	className,
}: {
	value: string | number;
	size?: number;
	className?: string;
}) {
	const t = String(value);
	return canDot(t) ? (
		<DotNumber value={t} size={size} className={className} />
	) : (
		<span className={className}>{t}</span>
	);
}

export function DotNumber({
	value,
	size = 44,
	className,
}: {
	value: string | number;
	size?: number;
	className?: string;
}) {
	const text = String(value);
	const chars = [...text].filter((c) => G[c] || c === ' ');
	const step = size / 7;
	const r = step * 0.4;
	let x = 0;
	const dots: { cx: number; cy: number }[] = [];
	for (const c of chars) {
		const g = G[c];
		if (g)
			g.forEach((row, y) =>
				[...row].forEach((on, i) => {
					if (on === '1')
						dots.push({ cx: x + i * step + step / 2, cy: y * step + step / 2 });
				}),
			);
		x += (g ? 5 : 3) * step + step;
	}
	const w = Math.max(step * 4, x);
	const h = size;

	return (
		<span className={cn(styles.root, className)}>
			<span style={HIDDEN}>{text}</span>
			<svg
				width={w}
				height={h}
				viewBox={`0 0 ${w} ${h}`}
				aria-hidden="true"
				className="block overflow-visible"
			>
				{dots.map((d, i) => (
					<circle key={i} cx={d.cx} cy={d.cy} r={r} fill="currentColor" />
				))}
			</svg>
		</span>
	);
}
