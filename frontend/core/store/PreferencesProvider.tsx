// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { createContext, useContext, useState, type ReactNode } from 'react';
import { useStore } from 'zustand';
import {
	createPreferencesStore,
	type PreferencesActions,
	type PreferencesState,
	type PreferencesStore,
} from './preferences.store';

const PreferencesContext = createContext<PreferencesStore | null>(null);

/** Gives the app its preferences, starting from what the server read out of the cookies. Mounted once, at the root. */
export const PreferencesProvider = ({
	initial,
	children,
}: {
	initial: PreferencesState;
	children: ReactNode;
}) => {
	const [store] = useState(() => createPreferencesStore(initial));
	return <PreferencesContext.Provider value={store}>{children}</PreferencesContext.Provider>;
};

/** One preference (or action), by selector, so a component re-renders only when that one changes. */
export const usePreferences = <T,>(
	selector: (state: PreferencesState & PreferencesActions) => T,
): T => {
	const store = useContext(PreferencesContext);
	if (!store) throw new Error('usePreferences must be used inside <PreferencesProvider>.');
	return useStore(store, selector);
};
