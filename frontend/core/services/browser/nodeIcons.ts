// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { sendHttpRequest } from '@core/http/client';

// Static icon assets are read as SVG text to generate theme variants.
export const loadNodeIcon = (url: string) => sendHttpRequest(url);
