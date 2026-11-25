// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const documentsBrowserService = {
	getPage: (documentId: string | number, page: string | number) =>
		sendHttpRequest(legacyEndpoints.documents.getPage(documentId, page)),
};
