// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it, vi } from 'vitest';
import type { BrowserEffects } from './browser';
import { createPreferencesStore, type PreferencesState } from './preferences.store';

const INITIAL: PreferencesState = { theme: 'dark', zoom: '90', text: 'm', language: 'en' };

const setup = (initial: PreferencesState = INITIAL) => {
	const effects: BrowserEffects = {
		writeCookie: vi.fn(),
		setRootData: vi.fn(),
		reload: vi.fn(),
	};
	return { effects, store: createPreferencesStore(initial, effects) };
};

describe('preferences store', () => {
	it('starts from what the server read, nothing else', () => {
		const { store } = setup({ theme: 'light', zoom: '100', text: 'l', language: 'ar' });
		expect(store.getState()).toMatchObject({
			theme: 'light',
			zoom: '100',
			text: 'l',
			language: 'ar',
		});
	});

	it('remembers a theme in the cookie the server reads, mirrors it on <html>, and holds it', () => {
		const { store, effects } = setup();
		store.getState().setTheme('light');
		expect(effects.writeCookie).toHaveBeenCalledWith('ff_theme', 'light');
		expect(effects.setRootData).toHaveBeenCalledWith('theme', 'light');
		expect(store.getState().theme).toBe('light');
		expect(effects.reload).not.toHaveBeenCalled();
	});

	it('does the same for the scale and the text size, under their own cookies', () => {
		const { store, effects } = setup();
		store.getState().setZoom('80');
		store.getState().setText('s');
		expect(effects.writeCookie).toHaveBeenCalledWith('ff_zoom', '80');
		expect(effects.writeCookie).toHaveBeenCalledWith('ff_text', 's');
		expect(effects.setRootData).toHaveBeenCalledWith('zoom', '80');
		expect(effects.setRootData).toHaveBeenCalledWith('text', 's');
		expect(store.getState()).toMatchObject({ zoom: '80', text: 's' });
	});

	it('writes the language cookie and reloads, because Arabic is rendered by the server', () => {
		const { store, effects } = setup();
		store.getState().setLanguage('ar');
		expect(effects.writeCookie).toHaveBeenCalledWith('ecl_lang', 'ar');
		expect(effects.reload).toHaveBeenCalledTimes(1);
		expect(store.getState().language).toBe('ar');
	});

	it('keeps each person apart: two stores never share a choice', () => {
		const a = setup();
		const b = setup();
		a.store.getState().setTheme('light');
		expect(b.store.getState().theme).toBe('dark');
	});

	it('tells a subscriber only when something changed', () => {
		const { store } = setup();
		const seen: string[] = [];
		store.subscribe((state) => seen.push(state.theme));
		store.getState().setTheme('light');
		expect(seen).toEqual(['light']);
	});
});
