// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

/* Screen changes move like iOS (owner, 19 Nov 2026: "a smooth transition between screens, like Apple iOS 27"): the
   page under the top bar is keyed on its path, so every navigation is an exit and an enter that React runs as a view
   transition. The old screen sinks back and blurs away, the new one rises in on the spring; a move along the
   dashboard toggle bar slides in its direction (`nav-forward` / `nav-back`). The top bar and the nav rail stay still,
   a change of period or filter on the same page does not animate, and reduced motion turns it all off
   (app/globals.css, "Screen transitions"). */

import { ViewTransition, type ReactNode } from 'react';
import { usePathname } from 'next/navigation';

const BY_TYPE = { 'nav-forward': 'ios-push', 'nav-back': 'ios-pop', default: 'ios-screen' };

export const PageTransition = ({ children }: { children: ReactNode }) => {
	const pathname = usePathname();
	return (
		<ViewTransition key={pathname} enter={BY_TYPE} exit={BY_TYPE} default="none">
			<div className="h-full">{children}</div>
		</ViewTransition>
	);
};
