/*
 * SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
 * All rights reserved.
 * SPDX-License-Identifier: Apache-2.0
 */

import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

/**
 * Extracts selector blocks and their custom properties (`--*`) from CSS source.
 */
function extractCustomProperties(css: string): Map<string, Map<string, string>> {
	const result = new Map<string, Map<string, string>>();

	// Strip comments
	const clean = css.replace(/\/\*[\s\S]*?\*\//g, '');

	// Match selector { body }
	// [^{};]+ ensures preceding statements ending in ';' are not included in the selector
	const blockRegex = /([^{};]+)\{([^{}]+)\}/g;
	let match: RegExpExecArray | null;

	while ((match = blockRegex.exec(clean)) !== null) {
		const rawSelector = match[1].trim();
		const body = match[2];

		// Normalize selector (collapse whitespace)
		const selector = rawSelector.replace(/\s+/g, ' ');

		const propRegex = /(--[a-zA-Z0-9_-]+)\s*:\s*([^;]+);/g;
		let propMatch: RegExpExecArray | null;

		let propsMap = result.get(selector);
		if (!propsMap) {
			propsMap = new Map<string, string>();
			result.set(selector, propsMap);
		}

		while ((propMatch = propRegex.exec(body)) !== null) {
			const propName = propMatch[1].trim();
			const propVal = propMatch[2].trim();
			propsMap.set(propName, propVal);
		}

		if (propsMap.size === 0) {
			result.delete(selector);
		}
	}

	return result;
}

describe('Theme token preservation guard', () => {
	const fixturePath = join(__dirname, '__fixtures__', 'globals.baseline.css');
	const globalsPath = join(__dirname, '..', '..', 'app', 'globals.css');
	const shadcnPath = join(__dirname, 'shadcn.css');

	const baselineCss = readFileSync(fixturePath, 'utf8').replace(/\r\n/g, '\n');
	const currentCss = readFileSync(globalsPath, 'utf8').replace(/\r\n/g, '\n');
	const shadcnCss = readFileSync(shadcnPath, 'utf8').replace(/\r\n/g, '\n');

	const baselineProps = extractCustomProperties(baselineCss);
	const currentProps = extractCustomProperties(currentCss);

	it('preserves all custom properties declared in baseline with identical values', () => {
		for (const [selector, props] of baselineProps) {
			const currentBlock = currentProps.get(selector);
			expect(
				currentBlock,
				`Expected selector block "${selector}" to still exist in globals.css`,
			).toBeDefined();

			for (const [propName, baselineVal] of props) {
				const currentVal = currentBlock?.get(propName);
				expect(
					currentVal,
					`Expected token "${propName}" in "${selector}" to exist in globals.css`,
				).toBeDefined();
				expect(
					currentVal,
					`Token "${propName}" in "${selector}" must have identical value`,
				).toBe(baselineVal);
			}
		}
	});

	it('asserts every alias in shadcn.css points to a token that exists in baseline', () => {
		// Collect all token names in baseline
		const allBaselineTokens = new Set<string>();
		for (const props of baselineProps.values()) {
			for (const token of props.keys()) {
				allBaselineTokens.add(token);
			}
		}

		// Find all var(--...) references in shadcn.css
		const varRefRegex = /var\(\s*(--[a-zA-Z0-9_-]+)/g;
		let match: RegExpExecArray | null;
		const referencedTokens = new Set<string>();

		while ((match = varRefRegex.exec(shadcnCss)) !== null) {
			referencedTokens.add(match[1]);
		}

		// The aliases defined inside shadcn.css itself (e.g. in @theme) can be referenced
		const definedInShadcn = new Set<string>();
		const defRegex = /(--[a-zA-Z0-9_-]+)\s*:/g;
		while ((match = defRegex.exec(shadcnCss)) !== null) {
			definedInShadcn.add(match[1]);
		}

		for (const token of referencedTokens) {
			const existsInBaseline = allBaselineTokens.has(token);
			const existsInShadcn = definedInShadcn.has(token);
			expect(
				existsInBaseline || existsInShadcn,
				`Alias reference "${token}" in shadcn.css must exist in baseline or shadcn.css`,
			).toBe(true);
		}
	});

	it('globals.css diff vs baseline only contains the additive import of shadcn.css', () => {
		const importRegex = /@import\s+['"][^'"]*shadcn\.css['"];?\n?/g;
		const strippedCurrent = currentCss.replace(importRegex, '');
		expect(strippedCurrent).toBe(baselineCss);
	});
});
