// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';

export type Prompt = {
	id: string;
	content: string;
};

export type Acronym = {
	id: string;
	name: string;
	description: string;
	created_at: string;
	updated_at: string;
};

export type SemanticCompilationStatus = {
	calculated: boolean;
	running: boolean;
	last_success_at: string | null;
	last_failure_at: string | null;
};

/** An on/off setting the instance keeps: read it, set it, get the stored value back. */
type Toggle = { enabled: boolean };

const toggle = (http: HttpClient, path: string) => ({
	get: () => http.get<Toggle>(path),
	setEnabled: (enabled: boolean) => http.put<Toggle>(path, { enabled }),
});

/** Every call throws an `ApiError` on failure. */
export const createSettingsServices = (http: HttpClient) => ({
	prompts: {
		get: () => http.get<Prompt[]>(endpoints.settings.prompts()),
		create: (data: { content?: string } = {}) =>
			http.post<Prompt>(endpoints.settings.prompts(), data),
		update: (id: string, data: { content?: string }) =>
			http.patch<Prompt>(endpoints.settings.prompt(id), data),
		delete: (id: string) => http.delete<void>(endpoints.settings.prompt(id)),
	},

	acronyms: {
		get: () => http.get<Acronym[]>(endpoints.settings.acronyms()),
		checkName: (name: string) =>
			http.get<{ exists: boolean }>(endpoints.settings.acronyms(), { query: { name } }),
		create: (data: { name: string; description?: string }) =>
			http.post<Acronym>(endpoints.settings.acronyms(), data),
		update: (id: string, data: { name?: string; description?: string }) =>
			http.patch<Acronym>(endpoints.settings.acronym(id), data),
		delete: (id: string) => http.delete<void>(endpoints.settings.acronym(id)),
	},

	semanticCompilation: {
		...toggle(http, endpoints.settings.semanticCompilation()),
		getStatus: () =>
			http.get<SemanticCompilationStatus>(endpoints.settings.semanticCompilationStatus()),
		reset: () => http.post<{ status: string }>(endpoints.settings.semanticCompilationReset()),
	},

	distinctValueProbing: toggle(http, endpoints.settings.distinctValueProbing()),

	piiDetection: toggle(http, endpoints.settings.piiDetection()),

	/** Instance-wide "Visualize SQL Results" toggle (Settings > Agent Settings). */
	visualization: toggle(http, endpoints.settings.visualization()),

	/** Instance-wide timeout for SQL the text-to-SQL agent runs (Settings > Agent Settings). */
	sqlQueryTimeout: {
		get: () => http.get<{ seconds: number }>(endpoints.settings.sqlQueryTimeout()),
		set: (seconds: number) =>
			http.put<{ seconds: number }>(endpoints.settings.sqlQueryTimeout(), { seconds }),
	},
});

export type SettingsServices = ReturnType<typeof createSettingsServices>;

const services = createSettingsServices(appHttp);

export const promptService = services.prompts;
export const acronymService = services.acronyms;
export const semanticCompilationService = services.semanticCompilation;
export const distinctValueProbingService = services.distinctValueProbing;
export const piiDetectionService = services.piiDetection;
export const visualizationService = services.visualization;
export const sqlQueryTimeoutService = services.sqlQueryTimeout;
