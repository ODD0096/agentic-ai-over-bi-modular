// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/**
 * The Ontology explorer's node library (owner request, 12 Nov 2026): every node on the `/exploration` canvas is
 * drawn as a white isometric tile carrying a 3-D icon of what it is (Cost Center = stacked coins, Invoice = a
 * document, …). One self-contained SVG per icon kind lives in `public/nodes/<kind>.svg`; this module decides
 * which kind a node gets and builds the theme/state variants Sigma loads as textures.
 *
 * Adding a kind: draw it with the `ontology-node-icons` skill (`.claude/skills/ontology-node-icons/`), which
 * writes `public/nodes/<kind>.svg`, then add an entry to `NODE_LIBRARY` below (title + keywords).
 */

import type { NodeType } from '@components/explorationPage/graph/nodeTypeColors';
import { loadNodeIcon } from '@core/services/browser/nodeIcons';

export type NodeIconKind =
	| 'cost_center'
	| 'business_unit'
	| 'budget_control'
	| 'general_ledger'
	| 'balance'
	| 'journal'
	| 'purchase_order'
	| 'purchase_requisition'
	| 'invoice'
	| 'goods_material'
	| 'people'
	| 'account'
	| 'currency'
	| 'calendar'
	| 'term'
	| 'schema'
	| 'column'
	| 'sql'
	| 'generic';

type NodeLibraryEntry = {
	/** What the icon shows — read by the library page / skill, and as the image's accessible title. */
	title: string;
	/** Matched against a node's normalised label (lower case, `_`/`-` as spaces). Empty: never matched by name. */
	keywords: RegExp[];
};

/**
 * The library, in keyword priority order: the first entry whose keywords match a node's name wins, so the more
 * specific concepts come first ("purchase requisition" before "purchase order", "journal" before "ledger",
 * "balance" before "account").
 */
export const NODE_LIBRARY: Record<NodeIconKind, NodeLibraryEntry> = {
	purchase_requisition: {
		title: 'Purchase requisition — a card with a $ sign',
		keywords: [/requisition/, /\bpr\b/],
	},
	purchase_order: {
		title: 'Purchase order — stacked discs with yellow rings',
		keywords: [/purchase.?order/, /\bpo\b/],
	},
	invoice: {
		title: 'Invoice — a standing document with lines',
		keywords: [/invoice/, /\bbill(s|ing)?\b/, /receivable|payable/],
	},
	journal: {
		title: 'Journal — a closed book with a yellow bookmark',
		keywords: [/journal/, /\bentr(y|ies)\b/, /posting/],
	},
	general_ledger: {
		title: 'General ledger — stacked ledger sheets with a bar chart',
		keywords: [/ledger/, /\bgl\b/, /trial.?balance/],
	},
	cost_center: {
		title: 'Cost center — stacked coins',
		keywords: [/cost.?cent/, /\bcost\b/, /expense/, /spend/],
	},
	budget_control: {
		title: 'Budget control — a desk calendar',
		keywords: [/budget/, /forecast/, /\bplan(s|ning)?\b/, /commitment/],
	},
	balance: { title: 'Balance — scales', keywords: [/balance/, /reconcil/] },
	business_unit: {
		title: 'Business unit — office buildings',
		keywords: [
			/business.?unit/,
			/segment/,
			/entit(y|ies)/,
			/compan(y|ies)/,
			/division/,
			/department/,
			/branch/,
			/\borg/,
		],
	},
	goods_material: {
		title: 'Goods / material — stacked cubes',
		keywords: [
			/goods/,
			/material/,
			/inventor/,
			/product/,
			/\bitems?\b/,
			/stock/,
			/\bsku\b/,
			/warehouse/,
		],
	},
	people: {
		title: 'People — two figures',
		keywords: [
			/customer/,
			/vendor/,
			/supplier/,
			/person/,
			/people/,
			/employee/,
			/position/,
			/\busers?\b/,
			/client/,
			/staff/,
			/headcount/,
		],
	},
	currency: {
		title: 'Currency / FX — coins and an exchange arrow',
		keywords: [/currenc/, /\bfx\b/, /exchange.?rate/],
	},
	account: {
		title: 'Account — a safe with a dial',
		keywords: [
			/account/,
			/\bcoa\b/,
			/\bbank\b/,
			/\bcash\b/,
			/\bdebt\b/,
			/\bloans?\b/,
			/facilit/,
		],
	},
	calendar: {
		title: 'Calendar / period — a tear-off date block',
		keywords: [
			/\bdates?\b/,
			/calendar/,
			/period/,
			/fiscal/,
			/\bmonths?\b/,
			/\byears?\b/,
			/time/,
		],
	},
	term: { title: 'Business term — a speech bubble', keywords: [] },
	schema: { title: 'Schema — stacked layers', keywords: [] },
	column: { title: 'Column — a pillar of cells', keywords: [] },
	sql: { title: 'SQL / query — a code card', keywords: [] },
	generic: { title: 'Data object — a database cylinder', keywords: [] },
};

/** The icon a node gets when its name matches no keyword, by its kind on the canvas. */
const KIND_DEFAULT: Record<NodeType, NodeIconKind> = {
	term: 'term',
	table: 'generic',
	schema: 'schema',
	column: 'column',
	columnAttribute: 'column',
	sqlAttribute: 'sql',
	sql: 'sql',
	customAnalysis: 'sql',
};

/** The neutral icon of a canvas kind (used by the legend, and for a node whose name matches no keyword). */
export const defaultNodeIcon = (kind: NodeType): NodeIconKind => KIND_DEFAULT[kind];

/** Node kinds whose name is a business concept, so their name picks the icon (structural leaves keep theirs). */
const NAMED_BY_LABEL: ReadonlySet<NodeType> = new Set<NodeType>(['table', 'term']);

const isIconKind = (value: string | null | undefined): value is NodeIconKind =>
	value != null && Object.prototype.hasOwnProperty.call(NODE_LIBRARY, value);

const normalise = (text: string) =>
	text
		.replace(/([a-z])([A-Z])/g, '$1 $2')
		.replace(/[_\-.]+/g, ' ')
		.toLowerCase();

/** The first library entry whose keywords match the text, if any. */
export const matchNodeIconByName = (text: string): NodeIconKind | null => {
	const name = normalise(text);
	const hit = (Object.keys(NODE_LIBRARY) as NodeIconKind[]).find((kind) =>
		NODE_LIBRARY[kind].keywords.some((pattern) => pattern.test(name)),
	);
	return hit ?? null;
};

/**
 * The icon for one node: an explicit kind first (e.g. one a module declares for its tables), then — for tables
 * and terms — a keyword match on the name and its synonyms, else the neutral default for the node's kind.
 */
export const resolveNodeIcon = (node: {
	kind: NodeType;
	label: string;
	explicitKind?: string | null;
	hints?: string[];
}): NodeIconKind => {
	if (isIconKind(node.explicitKind)) return node.explicitKind;
	if (NAMED_BY_LABEL.has(node.kind)) {
		const byName =
			matchNodeIconByName(node.label) ??
			(node.hints ?? []).map(matchNodeIconByName).find((kind) => kind != null);
		if (byName) return byName;
	}
	return KIND_DEFAULT[node.kind];
};

/** The static file of a kind (the light, normal look). */
export const nodeIconUrl = (kind: NodeIconKind) => `/nodes/${kind}.svg`;

export type NodeImageState = 'normal' | 'focused' | 'dimmed';
export type NodeImageTheme = 'light' | 'dark';

// Style overrides appended to a kind's SVG to make its variants. The class names are the contract every file in
// `public/nodes/` keeps (see the skill): .tt/.tl/.tr tile faces, .te tile edge, .sh shadow, .halo focus glow,
// .a/.b/.c object faces, .k outlines, .d/.ds details, .ln ruled lines, .cb0/.cb1 the cylinder gradient.
const DARK_STYLE =
	'.tt{fill:#2a2c31;stroke:#2a2c31}.tl{fill:#1e2024;stroke:#1e2024}.tr{fill:#18191c;stroke:#18191c}' +
	'.te{stroke:#363940}.sh{fill:#000;opacity:.55}.a{fill:#62666f}.b{fill:#51555e}.c{fill:#42454d}' +
	'.k{stroke:#80858f}.d{fill:#c2c6cd}.ds{stroke:#c2c6cd}.ln{stroke:#9a9fa8}' +
	'.cb0{stop-color:#62666f}.cb1{stop-color:#42454d}';
const FOCUSED_STYLE: Record<NodeImageTheme, string> = {
	light:
		'.halo{opacity:.6}.tt{fill:#fff7d2;stroke:#fff7d2}.tl{fill:#f6ecbd;stroke:#f6ecbd}' +
		'.tr{fill:#ebdd9d;stroke:#ebdd9d}.te{stroke:#f2dc3b}',
	dark:
		'.halo{opacity:.45}.tt{fill:#3b3726;stroke:#3b3726}.tl{fill:#2c291d;stroke:#2c291d}' +
		'.tr{fill:#232117;stroke:#232117}.te{stroke:#f2dc3b}',
};
const DIMMED_STYLE = '.root{opacity:.3}';

const sources = new Map<NodeIconKind, string>();
const variantUrls = new Map<string, string>();
let loading: Promise<void> | null = null;

/**
 * Fetches every library SVG once so its variants can be built as data URLs. Until it resolves (or if it fails),
 * `nodeImageUrl` falls back to the static light file, so the canvas always has something to draw.
 */
export const preloadNodeLibrary = (): Promise<void> => {
	if (loading) return loading;
	loading = Promise.all(
		(Object.keys(NODE_LIBRARY) as NodeIconKind[]).map(async (kind) => {
			try {
				const response = await loadNodeIcon(nodeIconUrl(kind));
				if (response.ok) sources.set(kind, await response.text());
			} catch {
				// Leave this kind on its static file.
			}
		}),
	).then(() => undefined);
	return loading;
};

/** The image Sigma draws for a node: its kind in the current theme and state. */
export const nodeImageUrl = (
	kind: NodeIconKind,
	state: NodeImageState,
	theme: NodeImageTheme,
): string => {
	if (state === 'normal' && theme === 'light') return nodeIconUrl(kind);
	const source = sources.get(kind);
	if (source == null) return nodeIconUrl(kind);
	const key = `${kind}|${state}|${theme}`;
	const cached = variantUrls.get(key);
	if (cached) return cached;
	let style = theme === 'dark' ? DARK_STYLE : '';
	if (state === 'focused') style += FOCUSED_STYLE[theme];
	if (state === 'dimmed') style += DIMMED_STYLE;
	const svg = source.replace('</svg>', `<style>${style}</style></svg>`);
	const url = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
	variantUrls.set(key, url);
	return url;
};
