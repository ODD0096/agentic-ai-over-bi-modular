// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { requirePlatformAdmin } from '@/auth/auth-guards';
import { UsersManager } from '@/features/settings/components/UsersManager';

const AdminUsersPage = async () => {
	// every organisation's accounts: platform administrators only; an organisation's administrator is sent to
	// their own people (/admin/people)
	await requirePlatformAdmin();
	return <UsersManager />;
};

export default AdminUsersPage;
