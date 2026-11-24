// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { settled } from '@core/services/legacy';
import { datasourceService } from './datasources.service';

/** @deprecated Transitional facade for legacy screens (see `core/services/legacy.ts`). */
export const datasourcesSettled = settled(datasourceService);

export {
	createDatasourceService,
	datasourceService,
	type DatasourceService,
	type NodePatch,
	type NodeUpdateResponse,
} from './datasources.service';
