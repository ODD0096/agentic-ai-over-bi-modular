// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { redirect } from 'next/navigation';
import { requireAdmin } from '@/auth/auth-guards';
import { userCan } from '@/auth/permissions';
import { isPlatformAdmin } from '@/auth/platform-admin';
import { Resource, Action } from '@core/migration/access';
import { AgentSettings } from '@features/settings/components/AgentSettings';
import { readAgentSettings } from '@lib/server/agent-settings';

const Page = async () => {
	const { user } = await requireAdmin();
	const identity = { id: user.id, role: user.role ?? null };
	if (!userCan(identity, { [Resource.Visualization]: [Action.Read] })) redirect('/settings');
	const settings = await readAgentSettings();
	const canEdit =
		isPlatformAdmin(user) && userCan(identity, { [Resource.Visualization]: [Action.Manage] });
	return <AgentSettings initialSettings={settings} canEdit={canEdit} />;
};

export default Page;
