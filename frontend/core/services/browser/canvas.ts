// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const canvasBrowserService = {
	getCollaborationToken: (pageId: string | number) =>
		sendHttpRequest(legacyEndpoints.canvas.getCollaborationToken(pageId), {
			cache: 'no-store',
		}),
	listExports: () => sendHttpRequest(legacyEndpoints.canvas.listExports()),
	exportPage: (pageId: string | number, format: string | number, language: string | number) =>
		sendHttpRequest(legacyEndpoints.canvas.exportPage(pageId, format, language), {
			cache: 'no-store',
		}),
};
