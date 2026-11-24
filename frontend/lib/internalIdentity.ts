// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { createHmac } from 'node:crypto';

export const INTERNAL_USER_HEADER = 'x-auto-ontology-user-id';
export const INTERNAL_ADMIN_HEADER = 'x-ecl-admin';
export const INTERNAL_TS_HEADER = 'x-auto-ontology-identity-ts';
export const INTERNAL_SIG_HEADER = 'x-auto-ontology-identity-sig';

const SECRET_ENV = 'INTERNAL_IDENTITY_SECRET';
const MIN_SECRET_LENGTH = 32;

const secret = (): string => {
	// Server-only: never a NEXT_PUBLIC_ variable, never sent to the browser.
	const value = process.env[SECRET_ENV] ?? '';
	if (value.length < MIN_SECRET_LENGTH) {
		throw new Error(`${SECRET_ENV} is not configured (at least ${MIN_SECRET_LENGTH} characters); the backend refuses unsigned identities.`);
	}
	return value;
};

/**
 * Forward the authenticated user identity across the private Next.js →
 * FastAPI hop, signed so the backend can tell it came from here: an
 * HMAC-SHA256 with INTERNAL_IDENTITY_SECRET over
 * `v1\n<user id>\n<unix seconds>\n<x-ecl-admin value or empty>`. FastAPI
 * verifies it in one place (`auto_ontology/server/identity.py`) and refuses a
 * missing, wrong or stale (> 60 s) signature with 401.
 *
 * `admin` is the frontend's own admin decision for routes that pass one; it is
 * covered by the same signature so it cannot be added or flipped on the way.
 * Build the headers per request: the timestamp ages out.
 */
export const buildInternalIdentityHeaders = (userId: string, options: { admin?: boolean } = {}): Record<string, string> => {
	const ts = String(Math.floor(Date.now() / 1000));
	const headers: Record<string, string> = { [INTERNAL_USER_HEADER]: userId, [INTERNAL_TS_HEADER]: ts };
	let admin = '';
	if (options.admin !== undefined) {
		admin = options.admin ? '1' : '0';
		headers[INTERNAL_ADMIN_HEADER] = admin;
	}
	headers[INTERNAL_SIG_HEADER] = createHmac('sha256', secret()).update(`v1\n${userId}\n${ts}\n${admin}`).digest('hex');
	return headers;
};
