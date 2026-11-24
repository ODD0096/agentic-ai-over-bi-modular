// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

// The original file of a document (a PDF opens in the browser), for a cited line.
export const GET = withPermission({ catalog: ['read'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
