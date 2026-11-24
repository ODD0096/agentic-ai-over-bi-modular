// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import { TableType } from '@/enums/datasources';
import { ExplorationLayer } from '@/enums/exploration';
import type {
	ColumnAttributeExplorationDetails,
	ColumnExplorationDetails,
	DataExplorationGraph,
	DataGraphEdgeDto,
	ExplorationDataNode,
	ExplorationLinkPathDto,
	ExplorationNode,
	ExplorationRelationshipsPageDto,
	ExplorationTermNode,
	ExplorationZonesMap,
	SemanticExplorationGraph,
	SqlAttributeExplorationDetails,
	SqlExplorationDetails,
	TableExplorationDetails,
	TermExplorationDetails,
} from '@/types/exploration';
import { pageQuery } from '@core/services/pagination';
import type { ItemResponse, ListResponse, PageParams } from '@core/services/types';

// The server caps the response at the same number regardless of what is sent (see MAX_EXPLORATION_GRAPH_NODES in
// auto_ontology/dal/datasources.py); it is sent explicitly so the intent is visible here rather than relying on the default.
const EXPLORATION_GRAPH_NODE_LIMIT = 500;

const graphQuery = (databaseId?: string) =>
	databaseId ? { database_id: databaseId } : { limit: EXPLORATION_GRAPH_NODE_LIMIT };

export type RelatedNodesPage = { data: ExplorationNode[]; total: number };

export const createExplorationService = (http: HttpClient) => ({
	getEdges: () => http.get<ListResponse<DataGraphEdgeDto[]>>(endpoints.exploration.edges()),

	/** Data-layer Exploration graph (`{ nodes, links }`) in a single request. */
	getDataExplorationGraph: (databaseId?: string) =>
		http.get<ItemResponse<DataExplorationGraph>>(endpoints.exploration.graph(), {
			query: graphQuery(databaseId),
		}),

	/** Semantic-layer Exploration graph (`{ nodes, links }`) in a single request. */
	getSemanticExplorationGraph: (databaseId?: string) =>
		http.get<ItemResponse<SemanticExplorationGraph>>(endpoints.exploration.semanticGraph(), {
			query: graphQuery(databaseId),
		}),

	getTableExplorationDetails: (tableId: string, params?: PageParams) =>
		http.get<ItemResponse<TableExplorationDetails>>(
			endpoints.exploration.tableDetails(tableId),
			{
				query: pageQuery(params),
			},
		),

	getTermExplorationDetails: (termId: string, params?: PageParams) =>
		http.get<ItemResponse<TermExplorationDetails>>(endpoints.exploration.termDetails(termId), {
			query: pageQuery(params),
		}),

	getColumnExplorationDetails: (columnId: string) =>
		http.get<ItemResponse<ColumnExplorationDetails>>(
			endpoints.exploration.columnDetails(columnId),
		),

	getColumnAttributeExplorationDetails: (attributeId: string, params?: PageParams) =>
		http.get<ItemResponse<ColumnAttributeExplorationDetails>>(
			endpoints.exploration.columnAttributeDetails(attributeId),
			{ query: pageQuery(params) },
		),

	getSqlAttributeExplorationDetails: (attributeId: string) =>
		http.get<ItemResponse<SqlAttributeExplorationDetails>>(
			endpoints.exploration.sqlAttributeDetails(attributeId),
		),

	getSqlExplorationDetails: (sqlId: string) =>
		http.get<ItemResponse<SqlExplorationDetails>>(endpoints.exploration.sqlDetails(sqlId)),

	/** The real hop chain connecting two Terms, for highlighting a clicked term-to-term edge. */
	getSemanticLinkPath: (termId: string, otherTermId: string) =>
		http.get<ItemResponse<ExplorationLinkPathDto>>(
			endpoints.exploration.termPath(termId, otherTermId),
		),

	/** One page of the nodes related to `nodeId` in `layer`, shaped into the exploration node types the graph draws. */
	getRelatedNodes: async (
		nodeId: string,
		layer: ExplorationLayer,
		params: PageParams,
	): Promise<RelatedNodesPage> => {
		const response = await http.get<ItemResponse<ExplorationRelationshipsPageDto>>(
			endpoints.exploration.nodeRelationships(nodeId),
			{ query: { layer, ...pageQuery(params) } },
		);

		const page = response.data;
		const nodes: ExplorationNode[] = (page?.nodes ?? []).map((node) => {
			if (layer === ExplorationLayer.Semantic) {
				return {
					id: node.id,
					name: node.name,
					description: null,
					synonyms: [],
					zones: [],
					layer: ExplorationLayer.Semantic,
					nodeType: 'term',
					relationshipCount: node.relationship_count,
					columnAttributesCount: 0,
					sqlAttributesCount: 0,
				} satisfies ExplorationTermNode;
			}
			return {
				id: node.id,
				name: node.name,
				description: null,
				layer: ExplorationLayer.Data,
				nodeType: (node.table_type || TableType.BASE_TABLE) as TableType,
				relationshipCount: node.relationship_count,
				databaseId: node.database_id ?? '',
				databaseName: '',
				schemaId: node.schema_id ?? '',
				schemaName: '',
				columnsCount: 0,
				sqlCount: 0,
				termsCount: 0,
				zones: [],
			} satisfies ExplorationDataNode;
		});
		return { data: nodes, total: page?.total ?? 0 };
	},

	getTableZonesMap: () =>
		http.get<ItemResponse<ExplorationZonesMap>>(endpoints.exploration.tableZones()),
});

export type ExplorationService = ReturnType<typeof createExplorationService>;

export const explorationService = createExplorationService(appHttp);
