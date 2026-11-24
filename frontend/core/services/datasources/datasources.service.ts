// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import type { Column, Database, DocumentSource, Schema, Table } from '@/types/datasources';
import { pageQuery } from '@core/services/pagination';
import type { ListResponse, PageParams, PagedResponse } from '@core/services/types';

/** Payload accepted by `PATCH /nodes/:id`; all fields optional. */
export type NodePatch = {
	description?: string;
	sample_values?: string[];
	description_certified?: boolean;
	/** A user id or a group id. Null or "" clears the owner. */
	owner_id?: string | null;
};

/** Response from the node update endpoint. */
export type NodeUpdateResponse = {
	id: string;
} & NodePatch;

/** The schemas endpoint returns a non-standard envelope (not `{ data, count }`). */
type SchemasEnvelope = {
	schemas_count: number;
	schemas: Omit<Schema, 'tables'>[];
};

/** The columns endpoint returns a table-scoped envelope with nested column rows. */
type ColumnsEnvelope = {
	table_name: string;
	schema_name: string;
	database_name: string;
	columns_count: number;
	columns: Pick<
		Column,
		| 'id'
		| 'ordinal_position'
		| 'column_name'
		| 'data_type'
		| 'description'
		| 'description_certified'
		| 'sample_values'
		| 'tags'
	>[];
};

/** What the columns endpoint sends: the envelope, plus the table's full count. */
type ColumnsPage = { data: ColumnsEnvelope; count: number; total: number };

/**
 * The catalog tree: databases, their schemas, tables and columns, read a level at a time as the person opens it.
 *
 * Several callers open the same node at once, so each read keeps one request in flight per key and hands the same answer to
 * every caller that asks while it is out. The entry is dropped when the request settles, so the next read asks again.
 */
export const createDatasourceService = (http: HttpClient) => {
	const schemasByDb = new Map<string, Promise<ListResponse<Schema[]>>>();
	const tablesBySchema = new Map<string, Promise<ListResponse<Table[]>>>();
	const columnsByTable = new Map<string, Promise<PagedResponse<Column[]>>>();

	/** Share one request per key while it is in flight. */
	const shared = <T>(
		cache: Map<string, Promise<T>>,
		key: string,
		read: () => Promise<T>,
	): Promise<T> => {
		const pending = cache.get(key);
		if (pending != null) return pending;
		const promise = read().finally(() => cache.delete(key));
		cache.set(key, promise);
		return promise;
	};

	return {
		getDBs: () => http.get<ListResponse<Database[]>>(endpoints.datasources.databases()),

		/** The organisation's document repositories and their documents, each with its linked Terms. */
		getDocuments: () =>
			http.get<{ sources: DocumentSource[] }>(endpoints.datasources.documents()),

		/** Schemas for one database; parallel callers with the same key share one HTTP request. */
		getSchemasForDatabase: (dbId: string) =>
			shared(schemasByDb, dbId, async (): Promise<ListResponse<Schema[]>> => {
				const raw = await http.get<SchemasEnvelope>(endpoints.datasources.schemas(dbId));
				const schemas: Schema[] = raw.schemas.map((s) => ({ ...s, tables: [] }));
				return { data: schemas, count: raw.schemas_count };
			}),

		/** Tables for one schema; parallel callers with the same key share one HTTP request. */
		getTablesForSchema: (schemaId: string, opts: { databaseName?: string } = {}) =>
			shared(
				tablesBySchema,
				[schemaId, opts.databaseName ?? ''].join('\0'),
				async (): Promise<ListResponse<Table[]>> => {
					const res = await http.get<ListResponse<Omit<Table, 'columns'>[]>>(
						endpoints.datasources.tables(schemaId),
						{
							query:
								opts.databaseName != null && opts.databaseName !== ''
									? { database_name: opts.databaseName }
									: undefined,
						},
					);
					const tables: Table[] = res.data.map((t) => ({ ...t, columns: [] }));
					return { data: tables, count: tables.length };
				},
			),

		/**
		 * Columns for one table, or one page of them when a window is given; parallel callers reading the same window share one
		 * HTTP request. `total` is what the table has in full, which a pager compares against.
		 */
		getColumnsForTable: (tableId: string, params: PageParams = {}) =>
			shared(
				columnsByTable,
				[tableId, params.skip ?? 0, params.limit ?? ''].join('\0'),
				async (): Promise<PagedResponse<Column[]>> => {
					const res = await http.get<ColumnsPage>(
						endpoints.datasources.columns(tableId),
						{
							query: pageQuery(params),
						},
					);
					const envelope = res.data;
					const columns: Column[] = (envelope.columns ?? []).map((c) => ({
						...c,
						database_name: envelope.database_name,
						schema_name: envelope.schema_name,
						table_name: envelope.table_name,
					}));
					return { data: columns, count: columns.length, total: res.total ?? 0 };
				},
			),

		/** Update mutable properties of any catalog node (Database, Schema, Table, or Column). */
		updateNode: (nodeId: string, patch: NodePatch) =>
			http.patch<NodeUpdateResponse>(endpoints.datasources.node(nodeId), patch),
	};
};

export type DatasourceService = ReturnType<typeof createDatasourceService>;

export const datasourceService = createDatasourceService(appHttp);
