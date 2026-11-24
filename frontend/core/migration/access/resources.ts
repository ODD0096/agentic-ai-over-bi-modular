// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/**
 * The application's permission vocabulary: every resource and the actions it knows. The literal tuples are kept here so Better Auth
 * can reject a misspelled action at compile time (a JSON import widens its arrays to `string[]`).
 */
export const applicationStatements = {
	analytics: ['read'],
	acronym: ['read', 'create', 'update', 'delete'],
	prompt: ['read', 'create', 'update', 'delete'],
	sso: ['read', 'manage'],
	conversation: ['read', 'write', 'delete'],
	chat: ['use'],
	analysis: ['read', 'manage'],
	catalog: ['read', 'edit'],
	connection: ['read', 'manage'],
	zone: ['read', 'manage'],
	group: ['read', 'manage'],
	tag: ['read', 'manage'],
	semanticCompilation: ['read', 'manage'],
	visualization: ['read', 'manage'],
	pii: ['read', 'manage'],
	modelInterchange: ['export', 'import'],
	apiToken: ['manage'],
} as const satisfies Record<string, readonly string[]>;

export type ApplicationStatements = typeof applicationStatements;
export type ResourceName = keyof ApplicationStatements;
export type ActionOf<R extends ResourceName> = ApplicationStatements[R][number];

/** The grants of one role: resource, then the actions it may take on it. */
export type ApplicationRole = {
	[R in ResourceName]?: Array<ActionOf<R>>;
};

/** A request to check: every listed action on every listed resource must be allowed. Example: `{ tag: ['manage'] }`. */
export type PermissionRequest = {
	[R in ResourceName]?: Array<ActionOf<R>>;
};

/** Resource names, so a component writes `Resource.Tag` and not the string `'tag'`. */
export const Resource = {
	Analytics: 'analytics',
	Acronym: 'acronym',
	Prompt: 'prompt',
	Sso: 'sso',
	Conversation: 'conversation',
	Chat: 'chat',
	Analysis: 'analysis',
	Catalog: 'catalog',
	Connection: 'connection',
	Zone: 'zone',
	Group: 'group',
	Tag: 'tag',
	SemanticCompilation: 'semanticCompilation',
	Visualization: 'visualization',
	Pii: 'pii',
	ModelInterchange: 'modelInterchange',
	ApiToken: 'apiToken',
} as const satisfies Record<string, ResourceName>;

/** Action names, so a component writes `Action.Manage` and not `'manage'`. */
export const Action = {
	Read: 'read',
	Create: 'create',
	Update: 'update',
	Delete: 'delete',
	Manage: 'manage',
	Edit: 'edit',
	Write: 'write',
	Use: 'use',
	Export: 'export',
	Import: 'import',
} as const;
