// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import type { ModelFormat } from '@/enums/modelInterchange';
import type { ImportModelResult } from '@/types/modelInterchange';

export type ImportModelOptions = {
	replace: boolean;
	embed: boolean;
};

export const createModelInterchangeService = (http: HttpClient) => ({
	/**
	 * Export the scoped model (catalog + semantic layer) as a YAML file blob in `format`. With `includeOntology` (Apache Ossie
	 * only) the blob is a zip that also holds the terms as an Ossie ontology and its mapping onto the semantic model.
	 */
	exportModel: (databaseIds: string[], format: ModelFormat, includeOntology = false) =>
		http.post<Blob>(
			endpoints.modelInterchange.export(),
			{ databases: databaseIds, format, include_ontology: includeOntology },
			{ responseType: 'blob' },
		),

	/**
	 * Import a native Auto Ontology or Apache Ossie model YAML file, applying it and optionally refreshing VDB embeddings. The
	 * backend detects the format from the file.
	 */
	importModel: (file: File, { replace, embed }: ImportModelOptions) => {
		const formData = new FormData();
		formData.append('file', file);
		return http.post<ImportModelResult>(endpoints.modelInterchange.import(), formData, {
			query: { replace, embed },
		});
	},
});

export type ModelInterchangeService = ReturnType<typeof createModelInterchangeService>;

export const modelInterchangeService = createModelInterchangeService(appHttp);
