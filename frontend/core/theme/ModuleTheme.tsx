// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { createContext, useContext, useState, useSyncExternalStore, type ReactNode } from 'react';

import { createPortal } from 'react-dom';

const subscribe = () => () => {};
const client = () => true;
const server = () => false;

const PortalContainer = createContext<HTMLElement | undefined>(undefined);
export const useModulePortal = () => useContext(PortalContainer);

export function ModuleTheme({
	module,
	children,
	className = 'contents',
}: {
	module?: string | null;
	children: ReactNode;
	className?: string;
}) {
	const mounted = useSyncExternalStore(subscribe, client, server);
	const [container, setContainer] = useState<HTMLDivElement | null>(null);
	return (
		<PortalContainer.Provider value={module ? (container ?? undefined) : undefined}>
			<div data-module={module ?? undefined} className={className}>
				{children}
			</div>
			{mounted &&
				module &&
				createPortal(
					<div data-module={module} className="contents" ref={setContainer} />,
					document.body,
				)}
		</PortalContainer.Provider>
	);
}
