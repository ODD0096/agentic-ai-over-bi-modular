// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { createStore } from 'zustand/vanilla';
import { browserEffects, type BrowserEffects } from './browser';

export type Theme = 'dark' | 'light';
export type Zoom = '80' | '90' | '100';
export type TextSize = 's' | 'm' | 'l';
export type Language = 'en' | 'ar';

/** What the person chose for how the app looks and reads. The server renders it from cookies (app/layout.tsx), so these are also the initial state. */
export type PreferencesState = {
	/** Dark (default) or light, in Linear's palette. */
	theme: Theme;
	/** The scale of the desktop layout. */
	zoom: Zoom;
	text: TextSize;
	language: Language;
};

export type PreferencesActions = {
	setTheme: (theme: Theme) => void;
	setZoom: (zoom: Zoom) => void;
	setText: (text: TextSize) => void;
	/** Arabic is right to left and rendered by the server, so the page reloads. */
	setLanguage: (language: Language) => void;
};

export type PreferencesStore = ReturnType<typeof createPreferencesStore>;

/** The cookie that holds each choice (the server reads these names). */
export const PREFERENCE_COOKIE = {
	theme: 'ff_theme',
	zoom: 'ff_zoom',
	text: 'ff_text',
	language: 'ecl_lang',
} as const;

/**
 * A store per request: the provider creates one from the server's own reading of the cookies, so nothing a person chose is ever
 * visible to another and the first client render matches the server's.
 */
export const createPreferencesStore = (
	initial: PreferencesState,
	effects: BrowserEffects = browserEffects,
) =>
	createStore<PreferencesState & PreferencesActions>()((set) => ({
		...initial,
		setTheme: (theme) => {
			effects.writeCookie(PREFERENCE_COOKIE.theme, theme);
			effects.setRootData('theme', theme);
			set({ theme });
		},
		setZoom: (zoom) => {
			effects.writeCookie(PREFERENCE_COOKIE.zoom, zoom);
			effects.setRootData('zoom', zoom);
			set({ zoom });
		},
		setText: (text) => {
			effects.writeCookie(PREFERENCE_COOKIE.text, text);
			effects.setRootData('text', text);
			set({ text });
		},
		setLanguage: (language) => {
			effects.writeCookie(PREFERENCE_COOKIE.language, language);
			set({ language });
			effects.reload();
		},
	}));
