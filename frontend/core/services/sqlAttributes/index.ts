// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { settled } from '@core/services/legacy';
import { sqlAttributeService } from './sqlAttributes.service';

/** @deprecated Transitional facade for legacy screens (see `core/services/legacy.ts`). */
export const sqlAttributesSettled = settled(sqlAttributeService);

export {
	createSqlAttributeService,
	sqlAttributeService,
	type SqlAttributeCreatePayload,
	type SqlAttributePatchPayload,
	type SqlAttributePatchResult,
	type SqlAttributeService,
	type SqlAttributeValidatePayload,
} from './sqlAttributes.service';
