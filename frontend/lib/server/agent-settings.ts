// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import 'server-only';
import { isVisualizationEnabled, SQL_QUERY_TIMEOUT_SECONDS_KEY } from '@lib/configurations';
import { getPrisma } from '@lib/prisma';
import { readSqlQueryTimeout } from '@lib/sqlQueryTimeout';
import type { AgentSettingsValues } from '@features/settings/hooks/useAgentSettings';

export const readAgentSettings = async (): Promise<AgentSettingsValues> => {
	const [visualization, timeout] = await Promise.all([
		isVisualizationEnabled(),
		getPrisma().configuration.findUnique({ where: { key: SQL_QUERY_TIMEOUT_SECONDS_KEY } }),
	]);
	return { visualization, timeoutSeconds: readSqlQueryTimeout(timeout?.value) };
};
