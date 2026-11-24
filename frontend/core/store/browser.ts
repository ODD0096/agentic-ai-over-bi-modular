// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/** The few things a store does to the page, kept apart so a test can replace them. */
export type BrowserEffects = {
	/** Remember a choice in a cookie the server reads on the next render (app/layout.tsx). A year, same site. */
	writeCookie: (name: string, value: string) => void;
	/** Mirror a choice on `<html data-…>` so it applies at once, without waiting for a render. */
	setRootData: (name: string, value: string) => void;
	reload: () => void;
};

export const browserEffects: BrowserEffects = {
	writeCookie: (name, value) => {
		document.cookie = `${name}=${value}; path=/; max-age=31536000; samesite=lax`;
	},
	setRootData: (name, value) => {
		document.documentElement.dataset[name] = value;
	},
	reload: () => window.location.reload(),
};

/**
 * `localStorage` that never throws: a private window, blocked site data or a full quota make it unavailable, and a preference
 * that cannot be remembered must not break the screen. Reads answer `null`, writes are dropped.
 */
export const safeLocalStorage: Pick<Storage, 'getItem' | 'setItem' | 'removeItem'> = {
	getItem: (key) => {
		try {
			return window.localStorage.getItem(key);
		} catch {
			return null;
		}
	},
	setItem: (key, value) => {
		try {
			window.localStorage.setItem(key, value);
		} catch {
			// not remembered
		}
	},
	removeItem: (key) => {
		try {
			window.localStorage.removeItem(key);
		} catch {
			// not remembered
		}
	},
};
