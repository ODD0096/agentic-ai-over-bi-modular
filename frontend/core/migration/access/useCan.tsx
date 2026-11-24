// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import type { ReactNode } from 'react';
import { useSession } from '@/auth/auth-client';
import { can } from './can';
import { staticPolicy } from './policy';
import type { PermissionRequest } from './resources';

/** Whether the signed-in person may do everything in `request`. False while the session is loading or when nobody is signed in. */
export const useCan = (request: PermissionRequest): boolean => {
	const { data } = useSession();
	return can(staticPolicy, data?.user?.role, request);
};

/**
 * Shows its children only to a person who may do `request`; others see `fallback` (nothing by default). This hides a control: the
 * server still enforces the permission on every route, so never rely on it for security.
 */
export const Can = ({
	do: request,
	fallback = null,
	children,
}: {
	do: PermissionRequest;
	fallback?: ReactNode;
	children: ReactNode;
}) => (useCan(request) ? <>{children}</> : <>{fallback}</>);
