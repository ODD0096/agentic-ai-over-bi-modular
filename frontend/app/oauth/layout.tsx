// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { Suspense, type ReactNode } from 'react';
import { Icon, IconName } from '@/common/icons';

const OAuthLayout = ({ children }: { children: ReactNode }) => (
	<div className="flex h-full w-full items-center justify-center bg-white p-6 dark:bg-zinc-950">
		<div className="flex flex-col items-center gap-6">
			<div className="flex items-center gap-2">
				<Icon name={IconName.NvidiaLogo} className="h-6 w-6" />
				<span className="text-lg font-semibold text-heading dark:text-zinc-100">
					Frontier Finance
				</span>
			</div>
			<Suspense fallback={null}>{children}</Suspense>
		</div>
	</div>
);

export default OAuthLayout;
