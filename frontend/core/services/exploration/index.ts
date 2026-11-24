// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { plainError } from '@lib/failText';
import { settled } from '@core/services/legacy';
import { explorationService, type RelatedNodesPage } from './exploration.service';

/**
 * @deprecated Transitional facade for legacy screens (see `core/services/legacy.ts`). `getRelatedNodes` keeps its old failure
 * shape: an empty page beside the error, which the relationships modal renders from.
 */
export const explorationSettled = {
	...settled(explorationService),
	getRelatedNodes: async (
		...args: Parameters<typeof explorationService.getRelatedNodes>
	): Promise<RelatedNodesPage & { error?: boolean; message?: string }> => {
		try {
			return await explorationService.getRelatedNodes(...args);
		} catch (failure) {
			return { data: [], total: 0, error: true, message: plainError(failure) };
		}
	},
};

export {
	createExplorationService,
	explorationService,
	type ExplorationService,
	type RelatedNodesPage,
} from './exploration.service';
