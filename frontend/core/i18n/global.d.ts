// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type adminFeedback from './messages/en/adminFeedback.json';
import type agentSettings from './messages/en/agentSettings.json';
import type common from './messages/en/common.json';
import type tags from './messages/en/tags.json';

// The English catalogue is the source of the message keys: `t('typo')` fails to compile. Add each new namespace here and in messages.ts.
declare module 'next-intl' {
	interface AppConfig {
		Locale: 'en' | 'ar';
		Messages: {
			adminFeedback: typeof adminFeedback;
			agentSettings: typeof agentSettings;
			common: typeof common;
			tags: typeof tags;
		};
	}
}
