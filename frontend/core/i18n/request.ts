// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { cookies } from 'next/headers';
import { getRequestConfig } from 'next-intl/server';
import { DEFAULT_LOCALE, LOCALE_COOKIE, isLocale } from './config';
import { loadMessages } from './messages';

/** What every server render knows about the language: the person's cookie, else English, with that language's messages. */
export default getRequestConfig(async () => {
	const jar = await cookies();
	const chosen = jar.get(LOCALE_COOKIE)?.value;
	const locale = isLocale(chosen) ? chosen : DEFAULT_LOCALE;
	return { locale, messages: await loadMessages(locale) };
});
