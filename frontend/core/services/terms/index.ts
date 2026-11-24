// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { settled } from '@core/services/legacy';
import { termService } from './terms.service';

/** @deprecated Transitional facade for legacy screens (see `core/services/legacy.ts`). */
export const termsSettled = settled(termService);

export {
	createTermService,
	termService,
	type ColumnAttributeUpdatePayload,
	type ColumnAttributeUpdateResult,
	type TermService,
	type TermsListParams,
	type TermsPage,
	type TermUpdatePayload,
	type TermUpdateResult,
} from './terms.service';
