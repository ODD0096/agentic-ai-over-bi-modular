'use client';

/* Admin → Agents as the Agent Studio (owner, 19 Nov 2026: "remove the current agent view, build it from scratch from
   these files, keep the current pictures of the agents" — docs/specs/agent-studio.tsx, Frontier_Finance_Admin_Agent_
   Studio_React.html and its three screenshots). Five tabs: the Chief of Staff on its own, the module agents one under
   another with a divider per module, the functional (platform) agents, the tools and the skills. A card opens a
   centered quick preview (never a side drawer, CLAUDE.md); in every pop-up the skills (by their exact name), tools,
   rights and model are bullet points, and a skill or a tool opens its own preview (owner, 19 Nov 2026: "bullet points,
   click through on the tools, for every screen").

   Unlike the reference (a frontend-only concept with illustrative ratings, prices and users), every figure here is a
   row of the platform: the team (/api/harness/v1/sidekick/team), the agent registry with its runs over 30 days
   (/api/admin/agents, ai_agent_run), the tool and skill library (/api/packs/admin/library). A team agent is switched
   on or off with a reason (the admin audit); the registry's prompt governance and the latest runs stay one click away.
   The pictures are the product owner's 3D figures (public/agents/). */

import { AgentRegistry, PinnedRuns } from '@/components/admin/AgentGovernance';
import { AGENT_FIGURES } from '@/components/personal/agents';
import { Suspense, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { FlowExplorer } from './flow/FlowExplorer';
import { createPortal } from 'react-dom';
import { type Agent as RegAgent } from './AgentTable';
import { DataRightsPicker, VersionHistory } from './AgentDataRights';
import S from './agentStudio.module.css';
import { plainError } from '@/lib/failText';

type TeamTool = { name: string; capability: string; action: string; data: string };
type TeamAgent = {
	id: string;
	name: string;
	module: string;
	module_title: string;
	store_module?: string | null;
	store_feature?: string | null;
	figure: string;
	role: string;
	instructions: string;
	tools: TeamTool[];
	skills: string[];
	examples: string[];
	action_rights: string;
	data_rights: string[];
	model: string;
	enabled: boolean;
	runs_30d: number;
	tokens_30d: number;
	tokens_estimated: boolean;
	cost_30d_usd: number | null;
	feedback: { up: number; down: number; comments: string[] };
	/** what an administrator may change: a specialist's skills, tools and instructions; how every agent runs */
	editable?: {
		skills?: string[];
		default_skills?: string[];
		tools?: string[];
		own_tools?: string[];
		instructions?: string;
		runtime?: AgentRuntime;
		/** the Chief of Staff: whether it calls the agents of the modules switched on */
		module_agents?: boolean;
	};
	/** the Chief of Staff: the module agents it calls for this organisation, with the tools they get */
	module_agents?: {
		id: string;
		name: string;
		module_title: string;
		role: string;
		tools: string[];
	}[];
};
/** How an agent runs, as its organisation set it (harness/sidekick/runtime.py) */
type AgentRuntime = {
	model: string;
	effort: string;
	hosting: string;
	daily_cost_usd: number;
	plugins_off: string[];
	plugins: string[];
	spent_today_usd: number;
	/** the objects it may read (table:<schema>.<table>, term:<id>); empty: every catalogued table */
	data_objects?: string[];
};
type RuntimeHost = {
	id: string;
	name: string;
	vendor: string;
	models: string;
	residency: string;
	needs: string[];
	status: 'connected' | 'requested' | 'not_connected';
};
type RuntimeOptions = {
	models: { id: string; label: string }[];
	efforts: string[];
	hosts: RuntimeHost[];
	max_daily_cost_usd: number;
	lead_effort: string;
	plugin_tools: Record<string, string[]>;
};
/** The Agent Store's modules (owner, 20 Nov 2026): the product catalogue's modules with their features, then the
    deprecated module folders. */
type StoreModule = {
	id: string;
	name: string;
	status: 'active' | 'deprecated';
	features: { code: string; name: string }[];
};
type Catalogue = {
	organisation: string;
	table: string;
	agents: RegAgent[];
	unregistered_runs_30d: number;
	store_modules?: StoreModule[];
};
type LibTool = {
	id: string;
	title: string;
	authority: string;
	description: string;
	where?: string;
	enabled: boolean;
};
type Capability = {
	id: string;
	tool_id: string;
	title: string;
	what: string;
	authority: string;
	when: string;
	limits?: string[];
};
type LibSkill = {
	ref: string;
	name: string;
	kind: string;
	tools: string[];
	body: string;
	source: string;
	status: string;
};
/** a tool, skill or plugin the reference names that does not exist yet: listed, never attachable or callable */
type ComingSoonItem = {
	id: string;
	name: string;
	purpose: string;
	authority?: string;
	agents?: string;
};
type Library = {
	tools: LibTool[];
	skills: LibSkill[];
	capabilities?: Capability[];
	coming_soon?: { tools: ComingSoonItem[]; skills: ComingSoonItem[]; plugins: ComingSoonItem[] };
};

/** The "Coming soon" cards of a library tab (owner, 20 Nov 2026): name, purpose, who it is for; no action. */
function ComingSoon({ items, icon }: { items: ComingSoonItem[]; icon: string }) {
	if (!items.length) return null;
	return (
		<>
			<div className={S.sectionHead}>
				<h2>Coming soon</h2>
				<p className={S.muted}>
					Named in the product specification, not built yet: they cannot be switched on,
					attached to a skill or called.
				</p>
			</div>
			<div className={S.libGrid}>
				{items.map((x) => (
					<div key={x.id} className={S.libCard} aria-disabled="true">
						<span className={S.libIcon}>
							<Icon name={icon} />
						</span>
						<b>{x.name}</b>
						<p>{x.purpose}</p>
						<span className={S.libFoot}>
							{x.authority ? <span className={S.badge}>{x.authority}</span> : null}
							<small>{x.agents ?? 'Coming soon'}</small>
						</span>
					</div>
				))}
			</div>
		</>
	);
}
type Run = {
	id: number;
	agent_id: string;
	agent_name: string;
	actor_name?: string;
	subject_type: string | null;
	failed: boolean;
	started_at: string;
};

/** A tool an agent uses: its name, and the key of its preview ("cap:<capability>" or "tool:<id>") when the library
 *  knows it. */
type ToolLink = { label: string; key: string | null };
/** One agent as the studio shows it: a team agent or a registered agent. */
type Card = {
	key: string;
	title: string;
	subtitle: string;
	figure: string;
	kind: string;
	moduleId: string;
	moduleTitle: string;
	status: 'On' | 'Off' | 'Deprecated' | 'Not built' | 'Coming soon';
	/** the Agent Store's module and feature (feature code; null: across the module) */
	storeModule: string;
	storeFeature: string | null;
	/** the feature the card stands for in the Agent Store ("01.03 · Performance Analysis") */
	eyebrow?: string;
	description: string;
	skills: string[];
	tools: ToolLink[];
	runs: number;
	tokens: number;
	cost: number | null;
	failed: number;
	feedback: { up: number; down: number } | null;
	crown?: boolean;
	team?: TeamAgent;
	reg?: RegAgent;
};
/** What a pop-up shows; `back` is where its Back button returns to. */
type View =
	| { kind: 'agent' | 'profile' | 'edit'; key: string }
	| { kind: 'skill'; name: string; back: View | null }
	| { kind: 'tool'; key: string; back: View | null }
	| { kind: 'plugin'; id: string };

type Plugin = {
	id: string;
	name: string;
	vendor: string;
	category: string;
	summary: string;
	reads: string[];
	drafts: string[];
	needs: string[];
	agents: string[];
	built: boolean;
	status: 'connected' | 'available' | 'requested' | 'not_connected';
	requested: boolean;
};

/** The headings of the functional agents' groups (their AI budget bucket, agents_registry.py). */
const FUNCTION_TITLE: Record<string, string> = {
	chat: 'Chat and questions',
	work: 'Work and processes',
	tile_analysis: 'Dashboard analysis',
	reports: 'Reports and decks',
	other: 'Platform services',
};

type Tab = 'functional' | 'modules' | 'tools' | 'skills' | 'plugins';

async function read<T>(url: string): Promise<T> {
	const r = await fetch(url, { cache: 'no-store' });
	if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? 'Not available');
	return r.json();
}

const figureName = (id: string) => AGENT_FIGURES.find((f) => f.id === id)?.name ?? '';
const words = (s: string) => s.replace(/[._]/g, ' ').replace(/^\w/, (c) => c.toUpperCase());
/** "Budgeting fpa · finance verification" -> "Finance verification" (a card's short label) */
const skillLabel = (name: string) => words(name.includes(' · ') ? name.split(' · ').pop()! : name);
/** "Commercial · insights" -> "Commercial · Insights": the skill's exact name, told apart by its module */
const skillFull = (name: string) => name.split(' · ').map(words).join(' · ');
const tokens = (n: number) =>
	n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n);
const usd = (n: number) => `$${n.toFixed(2)}`;
const when = (iso: string) =>
	new Date(iso).toLocaleString(undefined, {
		day: 'numeric',
		month: 'short',
		hour: '2-digit',
		minute: '2-digit',
	});
/** A soft tint behind each figure, one per figure so a face keeps its colour everywhere. */
const TINTS = ['tintA', 'tintB', 'tintC', 'tintD', 'tintE'] as const;
/** The reference's sixteen portraits (docs/specs/Frontier_Finance_Admin_Agent_Studio_React.html, owner 19 Nov 2026:
 *  "also use the new photos from the HTML"), saved as public/agents/studio/portrait-NN.webp: the faces of the
 *  agents outside the Chief of Staff's team, whose own 3D figures stay. */
// the turbaned portraits (04, and 07 with its embroidered cap) are left out (owner, 20 Nov 2026); their files stay
const PORTRAITS = Array.from({ length: 16 }, (_, i) => i).filter((i) => i !== 4 && i !== 7);
const portrait = (i: number) =>
	`portrait-${String(PORTRAITS[i % PORTRAITS.length]).padStart(2, '0')}`;
const isPortrait = (id: string) => id.startsWith('portrait-');
const tint = (figure: string) =>
	S[
		TINTS[
			(isPortrait(figure)
				? Number(figure.slice(9))
				: Math.max(
						0,
						AGENT_FIGURES.findIndex((f) => f.id === figure),
					)) % TINTS.length
		]!
	];
/** "read only: it never creates, approves…" -> a list: the clause before the colon, then what follows it */
const bullets = (text: string) =>
	text
		.split(/:\s+|\s·\s|;\s+/)
		.map((x) => x.trim())
		.filter(Boolean)
		.map((x) => x.charAt(0).toUpperCase() + x.slice(1));

// ----------------------------------------------------------------------------------------------- icons

const ICON: Record<string, ReactNode> = {
	sparkles: (
		<>
			<path d="M12 3l1.7 5.3L19 10l-5.3 1.7L12 17l-1.7-5.3L5 10l5.3-1.7L12 3Z" />
			<path d="M19 18l.7 1.3L21 20l-1.3.7L19 22l-.7-1.3L17 20l1.3-.7L19 18Z" />
		</>
	),
	arrow: <path d="M7 17 17 7M9 7h8v8" />,
	right: <path d="M4 12h16m-6-6 6 6-6 6" />,
	chevron: <path d="m9 18 6-6-6-6" />,
	back: <path d="m15 18-6-6 6-6" />,
	close: <path d="M18 6 6 18M6 6l12 12" />,
	layers: (
		<>
			<path d="m12 2 9 5-9 5-9-5 9-5Z" />
			<path d="m3 12 9 5 9-5M3 17l9 5 9-5" />
		</>
	),
	shield: (
		<>
			<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z" />
			<path d="m9 12 2 2 4-4" />
		</>
	),
	database: (
		<>
			<ellipse cx="12" cy="5" rx="9" ry="3" />
			<path d="M3 5v14c0 1.7 4 3 9 3s9-1.3 9-3V5M3 12c0 1.7 4 3 9 3s9-1.3 9-3" />
		</>
	),
	brain: (
		<path d="M12 5a4 4 0 0 0-8 1 4 4 0 0 0-1 6 4 4 0 0 0 1 6 4 4 0 0 0 8 1V5Zm0 0a4 4 0 0 1 8 1 4 4 0 0 1 1 6 4 4 0 0 1-1 6 4 4 0 0 1-8 1" />
	),
	lightning: <path d="m13 2-9 11h7l-1 9 10-13h-7l0-7Z" />,
	activity: <path d="M3 12h4l3-8 4 16 3-8h4" />,
	coin: (
		<>
			<circle cx="12" cy="12" r="9" />
			<path d="M15.5 8.5c-1.5-2-7-2-7 1 0 3 7 1 7 4 0 2-5 4-7 1M12 5v14" />
		</>
	),
	thumb: (
		<path d="M7 10v11H3V10h4Zm0 0 4-8c1.7 0 3 1.3 3 3v3h5.5a2 2 0 0 1 2 2.3l-1.4 8A2 2 0 0 1 18.1 20H7" />
	),
	wrench: (
		<path d="M20 6a5 5 0 0 1-7 6l-7.5 7.5a2.1 2.1 0 1 1-3-3L10 9a5 5 0 0 1 6-7l-3 3 3 3 4-2Z" />
	),
	book: (
		<>
			<path d="M5 4h15v17H6a3 3 0 0 1-3-3V6a2 2 0 0 1 2-2ZM3 18a3 3 0 0 1 3-3h14" />
			<path d="M8 8h8m-8 4h6" />
		</>
	),
	search: (
		<>
			<circle cx="11" cy="11" r="7" />
			<path d="m16 16 5 5" />
		</>
	),
	copy: (
		<>
			<rect x="8" y="8" width="12" height="12" rx="2" />
			<path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2" />
		</>
	),
	edit: <path d="m3 17-1 5 5-1L19 9l-4-4L3 17Zm10-10 4 4" />,
	crown: <path d="m3 7 5 5 4-7 4 7 5-5-2 12H5L3 7Z" />,
	file: (
		<>
			<path d="M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-7-7Z" />
			<path d="M13 2v7h7M8 14h8m-8 4h8" />
		</>
	),
	users: (
		<>
			<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
			<circle cx="9" cy="7" r="4" />
			<path d="M23 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8" />
		</>
	),
};
function Icon({ name, size = 16 }: { name: keyof typeof ICON; size?: number }) {
	return (
		<svg
			width={size}
			height={size}
			viewBox="0 0 24 24"
			fill="none"
			stroke="currentColor"
			strokeWidth="1.8"
			strokeLinecap="round"
			strokeLinejoin="round"
			aria-hidden="true"
		>
			{ICON[name]}
		</svg>
	);
}

/** The figure: the whole figure cropped to head and shoulders on its tint (large), or the head crop (small). */
function Figure({
	id,
	small = false,
	size = 44,
	card = false,
}: {
	id: string;
	small?: boolean;
	size?: number;
	/** on an agent card: the whole face in view (owner, 20 Nov 2026), never cropped */
	card?: boolean;
}) {
	// the product owner's figures are static files (as AgentAvatar shows them), not images to optimise; a reference
	// portrait is already head and shoulders, in one size
	if (isPortrait(id))
		return (
			// eslint-disable-next-line @next/next/no-img-element
			<img
				src={`/agents/studio/${id}${card ? '-cut' : ''}.webp`}
				alt=""
				width={small ? size : undefined}
				height={small ? size : undefined}
				className={
					small
						? `${S.bust} ${tint(id)}`
						: `${S.figure} ${S.portraitImg}${card ? ` ${S.cardFit}` : ''}`
				}
				draggable={false}
			/>
		);
	return small ? (
		// eslint-disable-next-line @next/next/no-img-element
		<img
			src={`/agents/${id}-bust.webp`}
			alt=""
			width={size}
			height={size}
			className={`${S.bust} ${tint(id)}`}
			draggable={false}
		/>
	) : (
		// eslint-disable-next-line @next/next/no-img-element
		<img
			src={card ? `/agents/${id}-bust.webp` : `/agents/${id}.webp`}
			alt=""
			className={card ? `${S.figure} ${S.cardFit}` : S.figure}
			draggable={false}
		/>
	);
}

// ----------------------------------------------------------------------------------------------- the cards

function teamCard(a: TeamAgent, caps: Map<string, string>): Card {
	const chief = a.id === 'chief_of_staff';
	return {
		key: `team:${a.id}`,
		title: chief ? 'Chief of Staff' : figureName(a.figure) || a.name,
		subtitle: chief ? 'Executive orchestrator' : a.name,
		figure: a.figure,
		kind: chief ? 'Functional agent' : 'Module agent',
		moduleId: a.module,
		moduleTitle: a.module_title,
		storeModule: a.store_module ?? a.module,
		storeFeature: a.store_feature ?? null,
		status: a.enabled ? 'On' : 'Off',
		description: a.role,
		skills: a.skills,
		tools: a.tools.map((t) => ({
			label: caps.get(t.capability) ?? words(t.name),
			key: caps.has(t.capability) ? `cap:${t.capability}` : null,
		})),
		runs: a.runs_30d,
		tokens: a.tokens_30d,
		cost: a.cost_30d_usd,
		failed: 0,
		feedback: a.feedback,
		crown: chief,
		team: a,
	};
}

function regCard(a: RegAgent, toolIds: Set<string>, face: string): Card {
	const parts = a.name.split(' — ');
	// the person its yaml declares (one registry, one person per agent); else a portrait by order
	const person =
		a.person ?? (a.figure && !a.figure.startsWith('portrait-') ? figureName(a.figure) : null);
	const moduleTitle =
		a.kind === 'module' && parts.length > 1 ? parts.slice(0, -1).join(' — ') : 'Platform';
	const raw = (a as RegAgent & { tools?: unknown[] }).tools ?? [];
	return {
		key: `reg:${a.id}`,
		// titled by what it does (the person names belong to the team); its face is one of the reference's portraits
		title:
			person ??
			(a.kind === 'module' && parts.length > 1 ? words(parts[parts.length - 1]!) : a.name),
		subtitle:
			a.kind === 'module'
				? person
					? words(parts[parts.length - 1]!)
					: moduleTitle
				: words(a.feature),
		figure: a.figure ?? face,
		kind: a.kind === 'module' ? 'Module agent' : 'Functional agent',
		moduleId: a.kind === 'module' ? a.id.split('.')[0]! : 'platform',
		moduleTitle,
		storeModule: a.store_module ?? (a.kind === 'module' ? a.id.split('.')[0]! : 'platform'),
		storeFeature: a.store_feature ?? null,
		status:
			a.status === 'coming_soon'
				? 'Coming soon'
				: a.status === 'deprecated'
					? 'Deprecated'
					: !a.implemented
						? 'Not built'
						: a.active
							? 'On'
							: 'Off',
		description: a.purpose,
		skills: [],
		tools: raw.map((t) => {
			const id = typeof t === 'string' ? t : String((t as { name?: string }).name ?? '');
			return { label: words(id), key: toolIds.has(id) ? `tool:${id}` : null };
		}),
		runs: a.runs_30d,
		tokens: a.tokens_30d ?? 0,
		cost: a.cost_30d_usd ?? null,
		failed: a.failed_30d,
		feedback: null,
		reg: a,
	};
}

function AgentCard({ c, onOpen }: { c: Card; onOpen: () => void }) {
	const chips = (c.skills.length ? c.skills.map(skillLabel) : c.tools.map((t) => t.label)).slice(
		0,
		4,
	);
	return (
		<button
			type="button"
			className={S.card}
			onClick={onOpen}
			aria-label={`${c.title}, ${c.subtitle}: open the quick preview`}
		>
			<span className={`${S.portrait} ${tint(c.figure)}`}>
				<Figure id={c.figure} card />
				<span className={S.open} aria-hidden="true">
					<Icon name="arrow" size={14} />
				</span>
				{c.status !== 'On' ? <span className={S.statusTag}>{c.status}</span> : null}
			</span>
			<span className={S.cardBody}>
				{c.eyebrow ? <small className={S.cardEyebrow}>{c.eyebrow}</small> : null}
				<b className={S.cardTitle}>
					{c.title}
					{c.crown ? (
						<span className={S.crown} aria-label="leads the team">
							<Icon name="crown" size={13} />
						</span>
					) : null}
				</b>
				<small className={S.cardSub}>{c.subtitle}</small>
				{chips.length ? (
					<span className={S.chips}>
						{chips.map((x) => (
							<span key={x} className={S.chip}>
								{x}
							</span>
						))}
					</span>
				) : (
					<span className={S.cardDesc}>{c.description}</span>
				)}
				{/* the tools line, unless the chips above are already the tools (an agent without skills) */}
				{c.tools.length && c.skills.length ? (
					<span className={S.toolsLine}>
						<Icon name="layers" size={13} />
						<span>
							<b>Tools:</b>{' '}
							{c.tools
								.slice(0, 4)
								.map((t) => t.label)
								.join(' · ')}
							{c.tools.length > 4 ? ` +${c.tools.length - 4}` : ''}
						</span>
					</span>
				) : null}
			</span>
			<span className={S.stats}>
				<span title="Runs in the last 30 days (ai_agent_run)">
					<Icon name="activity" size={13} />
					{c.runs} runs
				</span>
				<span
					title={
						c.cost !== null
							? 'Estimated model cost, last 30 days'
							: 'Tokens, last 30 days'
					}
				>
					{c.cost !== null ? usd(c.cost) : `${tokens(c.tokens)} tok`}
				</span>
				<span
					title={
						c.feedback
							? 'People’s feedback: helpful / not helpful'
							: 'Failed runs, last 30 days'
					}
				>
					{c.feedback ? (
						<>
							<Icon name="thumb" size={13} />
							{c.feedback.up}/{c.feedback.down}
						</>
					) : (
						`${c.failed} failed`
					)}
				</span>
			</span>
		</button>
	);
}

// ----------------------------------------------------------------------------------------------- the bullet lists

/** A titled list of bullets; an item with an action is a link that opens its own preview. */
function Bullets({
	icon,
	title,
	items,
	empty,
}: {
	icon: keyof typeof ICON;
	title: string;
	items: { label: ReactNode; sub?: string; onOpen?: () => void }[];
	empty?: string;
}) {
	return (
		<section className={S.bulletBlock} aria-label={title}>
			<h3>
				<Icon name={icon} />
				{title}
				{items.length > 1 ? <small>{items.length}</small> : null}
			</h3>
			{items.length ? (
				<ul className={S.bullets}>
					{items.map((x, i) => (
						<li key={i}>
							{x.onOpen ? (
								<button type="button" className={S.linkItem} onClick={x.onOpen}>
									<span>
										{x.label}
										{x.sub ? <small>{x.sub}</small> : null}
									</span>
									<Icon name="chevron" size={13} />
								</button>
							) : (
								<span>
									{x.label}
									{x.sub ? <small>{x.sub}</small> : null}
								</span>
							)}
						</li>
					))}
				</ul>
			) : (
				<p className={S.muted}>{empty ?? 'None'}</p>
			)}
		</section>
	);
}

/** An agent's skills, tools, rights and model as bullet lists; skills and tools open their own preview. */
function AgentFacts({
	c,
	onSkill,
	onTool,
}: {
	c: Card;
	onSkill: (name: string) => void;
	onTool: (key: string) => void;
}) {
	const t = c.team;
	return (
		<div className={S.facts}>
			<Bullets
				icon="lightning"
				title={`Skills${t?.editable ? ` (${t.skills.length} / 5)` : ''}`}
				items={c.skills.map((s) => ({ label: skillFull(s), onOpen: () => onSkill(s) }))}
				empty={t ? 'No skills of its own' : 'Skills are not assigned to platform agents'}
			/>
			<Bullets
				icon="layers"
				title="Tools"
				items={c.tools.map((x) => ({
					label: x.label,
					onOpen: x.key ? () => onTool(x.key!) : undefined,
				}))}
				empty="None of its own"
			/>
			<Bullets
				icon="shield"
				title="Rights to act"
				items={(t
					? bullets(t.action_rights)
					: [c.reg?.authority === 'propose' ? 'Read and propose drafts' : 'Read only']
				).map((x) => ({ label: x }))}
			/>
			<Bullets
				icon="database"
				title="Rights to data"
				items={(t
					? t.editable?.runtime?.data_objects?.length
						? t.editable.runtime.data_objects.map((o) =>
								o.startsWith('table:')
									? `Only ${o.slice(6)}`
									: `Only the ontology object ${o.slice(5)} and its tables`,
							)
						: t.data_rights
					: [
							c.reg?.scope === 'platform'
								? 'The organisation’s own data'
								: `Its module: ${c.moduleTitle}`,
						]
				).map((x) => ({ label: x.charAt(0).toUpperCase() + x.slice(1) }))}
			/>
			<Bullets
				icon="brain"
				title="Model"
				items={[{ label: t?.model ?? c.reg?.model ?? 'The platform’s default model' }]}
			/>
		</div>
	);
}

// ----------------------------------------------------------------------------------------------- pop-ups

/** A centered glass pop-up (CLAUDE.md: cards open in the middle, never a side drawer). */
function Popup({
	label,
	onClose,
	children,
	wide = false,
}: {
	label: string;
	onClose: () => void;
	children: ReactNode;
	wide?: boolean;
}) {
	const box = useRef<HTMLDivElement>(null);
	const close = useRef(onClose);
	// the latest onClose for Escape, without re-running the focus effect on every render
	useEffect(() => {
		close.current = onClose;
	});
	useEffect(() => {
		const back = document.activeElement as HTMLElement | null;
		box.current?.focus();
		const key = (e: KeyboardEvent) => e.key === 'Escape' && close.current();
		document.addEventListener('keydown', key);
		return () => {
			document.removeEventListener('keydown', key);
			back?.focus?.();
		};
	}, []);
	if (typeof document === 'undefined') return null;
	return createPortal(
		<div className={S.overlay} onClick={onClose}>
			<div
				ref={box}
				className={wide ? `${S.popup} ${S.popupWide}` : S.popup}
				role="dialog"
				aria-modal="true"
				aria-label={label}
				tabIndex={-1}
				onClick={(e) => e.stopPropagation()}
			>
				<button type="button" className={S.close} onClick={onClose} aria-label="Close">
					<Icon name="close" size={16} />
				</button>
				{children}
			</div>
		</div>,
		document.body,
	);
}

function Head({ c, eyebrow }: { c: Card; eyebrow: string }) {
	return (
		<>
			<p className={S.eyebrow}>{eyebrow}</p>
			<div className={S.previewHead}>
				<span className={`${S.previewPic} ${tint(c.figure)}`}>
					<Figure id={c.figure} />
				</span>
				<div>
					<small className={S.eyebrow}>
						{c.kind}
						{c.moduleTitle && c.moduleTitle !== c.kind ? ` · ${c.moduleTitle}` : ''}
					</small>
					<h2 className={S.previewName}>{c.title}</h2>
					<p className={S.muted}>{c.subtitle}</p>
					<span className={c.status === 'On' ? S.on : S.off}>
						<i aria-hidden="true" />
						{c.status === 'On' ? 'Switched on' : c.status}
					</span>
				</div>
			</div>
		</>
	);
}

function Kpis({ c }: { c: Card }) {
	return (
		<div className={S.kpis}>
			<div>
				<Icon name="activity" />
				<b>{c.runs}</b>
				<small>Runs · 30 days</small>
			</div>
			<div>
				<Icon name="coin" />
				<b>{c.cost !== null ? usd(c.cost) : tokens(c.tokens)}</b>
				<small>{c.cost !== null ? 'Est. cost · 30 days' : 'Tokens · 30 days'}</small>
			</div>
			<div>
				<Icon name="thumb" />
				<b>{c.feedback ? `${c.feedback.up} / ${c.feedback.down}` : c.failed}</b>
				<small>{c.feedback ? 'Helpful / not' : 'Failed · 30 days'}</small>
			</div>
		</div>
	);
}

/** The agent's data flow as a pop-up over the Agent Store (owner, 20 Nov 2026: "show the visual dependency as a pop-up,
 *  not straight to the Data & AI Flow Explorer tab"). The explorer keeps its view in the address, so the pop-up sets the
 *  agent view on this page's address while it is open and takes it away when it closes. */
function DataFlowPopup({
	agentId,
	title,
	onClose,
}: {
	agentId: string;
	title: string;
	onClose: () => void;
}) {
	const router = useRouter();
	const pathname = usePathname();
	useEffect(() => {
		router.replace(`${pathname}?${new URLSearchParams({ view: 'agent', agent_id: agentId })}`, {
			scroll: false,
		});
		return () => router.replace(pathname, { scroll: false });
	}, [agentId, pathname, router]);
	return (
		<Popup label={`${title}: data flow`} onClose={onClose} wide>
			<p className={S.eyebrow}>Data flow</p>
			<div className={S.flowFrame}>
				<Suspense fallback={<div className={S.skeleton} />}>
					<FlowExplorer />
				</Suspense>
			</div>
			<div className={S.actions}>
				<a className={S.btn} href={`/admin/data-flow?view=agent&agent_id=${agentId}`}>
					Open in Data &amp; AI Flow Explorer
				</a>
				<button type="button" className={S.btnMain} onClick={onClose}>
					Close
				</button>
			</div>
		</Popup>
	);
}

function AgentPreview({
	c,
	onSkill,
	onTool,
	onProfile,
	onEdit,
	onClose,
}: {
	c: Card;
	onSkill: (name: string) => void;
	onTool: (key: string) => void;
	onProfile: () => void;
	onEdit: (() => void) | null;
	onClose: () => void;
}) {
	const [flow, setFlow] = useState(false);
	return (
		<Popup label={`${c.title}: quick preview`} onClose={onClose}>
			{flow && c.team ? (
				<DataFlowPopup
					agentId={`cos.${c.team.id}`}
					title={c.title}
					onClose={() => setFlow(false)}
				/>
			) : null}
			<Head c={c} eyebrow="Agent quick preview" />
			<p className={S.previewDesc}>{c.description}</p>
			<AgentFacts c={c} onSkill={onSkill} onTool={onTool} />
			<Kpis c={c} />
			<div className={S.actions}>
				{onEdit ? (
					<button type="button" className={S.btn} onClick={onEdit}>
						<Icon name="edit" /> Edit agent
					</button>
				) : null}
				{c.team ? (
					// what this agent is configured to use and what its recorded runs actually read (Admin → Data & AI
					// Flow Explorer, Agent View)
					<button type="button" className={S.btn} onClick={() => setFlow(true)}>
						View data flow
					</button>
				) : null}
				<button type="button" className={S.btnMain} onClick={onProfile}>
					Open full profile <Icon name="right" />
				</button>
			</div>
		</Popup>
	);
}

function SkillPreview({
	skill,
	name,
	tools,
	users,
	onTool,
	onAgent,
	onBack,
	onClose,
}: {
	skill: LibSkill | null;
	name: string;
	tools: Map<string, string>;
	users: Card[];
	onTool: (key: string) => void;
	onAgent: (key: string) => void;
	onBack: (() => void) | null;
	onClose: () => void;
}) {
	const [copied, setCopied] = useState(false);
	// the skill's own text as its points: its list items ("- …" or lines) when it has them, else its sentences; a
	// leading "…:" is the introduction, not a point
	const body = skill?.body ?? '';
	const parts = (
		/\s-\s|\n/.test(body) ? body.split(/\s+-\s+|\n+/) : body.split(/(?<=[.!?])\s+(?=[A-Z])/)
	)
		.map((x) => x.replace(/^[-•]\s*/, '').trim())
		.filter(Boolean);
	const intro = parts.length > 1 && parts[0]!.endsWith(':') ? parts.shift()! : '';
	return (
		<Popup label={`${skillFull(name)}: skill preview`} onClose={onClose}>
			<p className={S.eyebrow}>Skill quick preview</p>
			<div className={S.skillHead}>
				<span className={S.skillIcon}>
					<Icon name="book" size={22} />
				</span>
				<div>
					<small className={S.eyebrow}>Skill / {skill?.ref ?? name}</small>
					<h2 className={S.previewName}>{skillFull(name)}</h2>
					<p className={S.muted}>
						{skill
							? `${words(skill.kind)} skill · ${skill.source} · ${skill.status}`
							: 'Not in this organisation’s library'}
					</p>
				</div>
			</div>
			{parts.length ? (
				<div className={S.skillBox}>
					<div className={S.skillBoxHead}>
						<Icon name="file" />
						<b>The skill, word for word</b>
						<small>
							{parts.length} {parts.length === 1 ? 'point' : 'points'}
						</small>
					</div>
					{intro ? <p className={S.muted}>{intro}</p> : null}
					<ol className={S.steps}>
						{parts.map((x, i) => (
							<li key={i}>
								<span>{i + 1}</span>
								{x}
							</li>
						))}
					</ol>
				</div>
			) : null}
			<div className={S.facts}>
				<Bullets
					icon="wrench"
					title="Required tools"
					items={(skill?.tools ?? []).map((t) => ({
						label: tools.get(t) ?? words(t),
						onOpen: () => onTool(`tool:${t}`),
					}))}
				/>
				<Bullets
					icon="users"
					title="Used by agents"
					items={users.map((u) => ({
						label: (
							<span className={S.agentItem}>
								<Figure id={u.figure} small size={26} />
								{u.title}
							</span>
						),
						sub: u.subtitle,
						onOpen: () => onAgent(u.key),
					}))}
					empty="No team agent has this skill."
				/>
			</div>
			<div className={S.actions}>
				{onBack ? (
					<button type="button" className={S.btn} onClick={onBack}>
						<Icon name="back" /> Back
					</button>
				) : null}
				<button
					type="button"
					className={S.btnMain}
					onClick={() => {
						void navigator.clipboard
							?.writeText(skill?.ref ?? name)
							.then(() => setCopied(true));
					}}
				>
					<Icon name="copy" /> {copied ? 'Copied' : 'Copy skill ID'}
				</button>
			</div>
			{skill ? <VersionHistory subject={`skill:${skill.ref}`} /> : null}
		</Popup>
	);
}

/** A tool: what it does, its authority and limits, which agents use it (and with what rights), which skills need it. */
function ToolPreview({
	toolKey,
	lib,
	team,
	onAgent,
	onSkill,
	onBack,
	onClose,
}: {
	toolKey: string;
	lib: Library | null;
	team: Card[];
	onAgent: (key: string) => void;
	onSkill: (name: string) => void;
	onBack: (() => void) | null;
	onClose: () => void;
}) {
	const [kind, id] = [
		toolKey.slice(0, toolKey.indexOf(':')),
		toolKey.slice(toolKey.indexOf(':') + 1),
	];
	const cap = kind === 'cap' ? (lib?.capabilities ?? []).find((c) => c.id === id) : undefined;
	const tool = kind === 'tool' ? (lib?.tools ?? []).find((t) => t.id === id) : undefined;
	const title = cap?.title ?? tool?.title ?? words(id);
	const users = team.filter((c) => c.team?.tools.some((t) => t.capability === id));
	const skills = (lib?.skills ?? []).filter((s) => s.tools.includes(id));
	return (
		<Popup label={`${title}: tool preview`} onClose={onClose}>
			<p className={S.eyebrow}>Tool quick preview</p>
			<div className={S.skillHead}>
				<span className={S.skillIcon}>
					<Icon name="wrench" size={22} />
				</span>
				<div>
					<small className={S.eyebrow}>Tool / {cap?.id ?? tool?.id ?? id}</small>
					<h2 className={S.previewName}>{title}</h2>
					<p className={S.muted}>
						{cap
							? `${words(cap.authority)} · used by the Chief of Staff and its team`
							: tool
								? `${words(tool.authority)} · ${tool.enabled ? 'switched on' : 'switched off'}${tool.where ? ` · ${tool.where}` : ''}`
								: 'Not in this organisation’s library'}
					</p>
				</div>
			</div>
			{cap?.what || tool?.description ? (
				<p className={S.previewDesc}>{cap?.what ?? tool?.description}</p>
			) : null}
			<div className={S.facts}>
				{cap?.when ? (
					<Bullets
						icon="lightning"
						title="When it may run"
						items={[{ label: cap.when }]}
					/>
				) : null}
				{cap?.limits?.length ? (
					<Bullets
						icon="shield"
						title="Limits"
						items={cap.limits.map((x) => ({ label: x }))}
					/>
				) : null}
				{cap ? (
					<Bullets
						icon="users"
						title="Agents that use it"
						items={users.map((u) => {
							const t = u.team!.tools.find((x) => x.capability === id)!;
							return {
								label: (
									<span className={S.agentItem}>
										<Figure id={u.figure} small size={26} />
										{u.title}
									</span>
								),
								sub: `${t.action} · ${t.data}`,
								onOpen: () => onAgent(u.key),
							};
						})}
						empty="No team agent uses it."
					/>
				) : (
					<Bullets
						icon="book"
						title="Skills that need it"
						items={skills.map((s) => ({
							label: skillFull(s.name),
							onOpen: () => onSkill(s.name),
						}))}
						empty="No skill names it."
					/>
				)}
			</div>
			{onBack ? (
				<div className={S.actions}>
					<button type="button" className={S.btn} onClick={onBack}>
						<Icon name="back" /> Back
					</button>
				</div>
			) : null}
			<VersionHistory subject={`tool:${kind === 'tool' ? id : toolKey}`} />
		</Popup>
	);
}

function Profile({
	c,
	runs,
	onSkill,
	onTool,
	onClose,
}: {
	c: Card;
	runs: Run[];
	onSkill: (name: string) => void;
	onTool: (key: string) => void;
	onClose: () => void;
}) {
	const t = c.team;
	const mine = runs.filter((r) => (c.reg ? r.agent_id === c.reg.id : false)).slice(0, 8);
	return (
		<Popup label={`${c.title}: full profile`} onClose={onClose} wide>
			<Head c={c} eyebrow="Agent profile" />
			<div className={S.soul}>
				<div className={S.skillBoxHead}>
					<Icon name="file" />
					<b>{t ? 'Instructions' : 'What it does'}</b>
					<small>{t ? 'the agent’s brief, as the runtime gives it' : c.reg?.id}</small>
				</div>
				<p>{t ? t.instructions : c.description}</p>
			</div>
			<AgentFacts c={c} onSkill={onSkill} onTool={onTool} />
			{t?.examples.length ? (
				<Bullets
					icon="lightning"
					title="Asked for things like"
					items={t.examples.map((x) => ({ label: x }))}
				/>
			) : null}
			{t ? (
				<Bullets
					icon="thumb"
					title={`What people said (${t.feedback.up} helpful, ${t.feedback.down} not)`}
					items={t.feedback.comments.map((x) => ({ label: x }))}
					empty="No comments yet."
				/>
			) : c.reg ? (
				<>
					<Bullets
						icon="activity"
						title="Where it runs"
						items={[
							{ label: c.reg.runs_in ?? '—', sub: 'code' },
							{ label: words(c.reg.feature), sub: 'feature' },
							{
								label: c.reg.last_run ? when(c.reg.last_run) : 'Not yet',
								sub: 'last run',
							},
						]}
					/>
					<Bullets
						icon="activity"
						title="Latest runs"
						items={mine.map((r) => ({
							label: `${when(r.started_at)} · ${r.actor_name ? `for ${r.actor_name}` : 'scheduled'}`,
							sub: [r.subject_type?.replace(/_/g, ' '), r.failed ? 'failed' : '']
								.filter(Boolean)
								.join(' · '),
						}))}
						empty="None among the latest runs."
					/>
				</>
			) : null}
			<Kpis c={c} />
		</Popup>
	);
}

/** Edit a team agent (owner, 19 Nov 2026: "more edit rights"): on or off, its skills (at most five, from the library;
 *  none chosen keeps its module's), its tools (a subset of its own: narrowed, never extended) and the organisation's
 *  own instructions added to its brief. Saved through the audited settings with a reason; the runtime runs the agent
 *  as set (harness/sidekick/team.effective). Every agent, the Chief of Staff included, also gets how it runs (owner,
 *  19 Nov 2026: "cost limits, the LLM model, where hosted (Azure etc), plugins"): its model and effort, its hosting
 *  (only a host this platform calls; any other is requested), a daily cost limit and its plugins (runtime.py). */
function EditAgent({
	c,
	library,
	runtime,
	plugins,
	onClose,
	onSaved,
}: {
	c: Card;
	library: LibSkill[];
	runtime: RuntimeOptions | null;
	plugins: Plugin[];
	onClose: () => void;
	onSaved: () => void;
}) {
	const a = c.team!;
	const ed = a.editable;
	const own = ed?.own_tools;
	const rt = ed?.runtime;
	const [on, setOn] = useState(a.enabled);
	const [skills, setSkills] = useState<string[]>(ed?.skills ?? []);
	const [tools, setTools] = useState<string[]>(ed?.tools?.length ? ed.tools : (own ?? []));
	const [extra, setExtra] = useState(ed?.instructions ?? '');
	const [model, setModel] = useState(rt?.model ?? 'default');
	const [effort, setEffort] = useState(rt?.effort ?? 'default');
	const [hosting, setHosting] = useState(rt?.hosting ?? 'platform_gateway');
	const [cost, setCost] = useState(String(rt?.daily_cost_usd ?? 0));
	const [pluginsOff, setPluginsOff] = useState<string[]>(rt?.plugins_off ?? []);
	const [dataObjects, setDataObjects] = useState<string[]>(rt?.data_objects ?? []);
	const requestedBefore = (runtime?.hosts ?? [])
		.filter((h) => h.status === 'requested')
		.map((h) => h.id);
	const [hostRequests, setHostRequests] = useState<string[]>(requestedBefore);
	const [modulesOn, setModulesOn] = useState(ed?.module_agents ?? true);
	const offTools = new Set(pluginsOff.flatMap((p) => runtime?.plugin_tools[p] ?? []));
	const [reason, setReason] = useState('');
	const [error, setError] = useState('');
	const [busy, setBusy] = useState(false);
	const toggle = (list: string[], set: (v: string[]) => void, x: string, max?: number) => {
		if (list.includes(x)) set(list.filter((y) => y !== x));
		else if (!max || list.length < max) set([...list, x]);
	};
	const save = async () => {
		if (reason.trim().length < 5) {
			setError('Give a reason (at least 5 characters).');
			return;
		}
		if (own && tools.filter((t) => !offTools.has(t)).length === 0) {
			setError('Keep at least one tool (a plugin switched off takes its tools away).');
			return;
		}
		const limit = Number(cost);
		if (
			rt &&
			(!Number.isInteger(limit) ||
				limit < 0 ||
				limit > (runtime?.max_daily_cost_usd ?? 10000))
		) {
			setError(
				`The daily cost limit is a whole number of dollars, 0 to ${runtime?.max_daily_cost_usd ?? 10000}.`,
			);
			return;
		}
		const changes: Record<string, unknown> = {
			[a.id === 'chief_of_staff' ? 'sidekick.enabled' : `team.${a.id}`]: on,
		};
		if (a.id === 'chief_of_staff' && ed?.module_agents !== undefined)
			changes['sidekick.module_agents'] = modulesOn;
		if (rt) {
			changes[`agent.${a.id}.model`] = model;
			changes[`agent.${a.id}.effort`] = effort;
			changes[`agent.${a.id}.hosting`] = hosting;
			changes[`agent.${a.id}.daily_cost_usd`] = limit;
			changes[`agent.${a.id}.plugins_off`] = pluginsOff;
			changes[`agent.${a.id}.data_objects`] = dataObjects;
			if ([...hostRequests].sort().join() !== [...requestedBefore].sort().join())
				changes['hosting.requested'] = hostRequests;
		}
		if (own) {
			changes[`team.${a.id}.skills`] = skills;
			// all its own tools selected = no narrowing (an empty list keeps the defaults)
			changes[`team.${a.id}.tools`] = tools.length === own.length ? [] : tools;
			changes[`team.${a.id}.instructions`] = extra;
		}
		setBusy(true);
		const r = await fetch('/api/harness/v1/sidekick/settings', {
			method: 'PUT',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ changes, reason }),
		});
		setBusy(false);
		if (!r.ok) {
			setError((await r.json().catch(() => ({}))).detail ?? 'Not saved');
			return;
		}
		onSaved();
	};
	return (
		<Popup label={`Edit ${c.title}`} onClose={onClose} wide>
			<p className={S.eyebrow}>Edit agent</p>
			<div className={S.editHead}>
				<Figure id={c.figure} small size={52} />
				<div>
					<h2 className={S.previewName}>{c.title}</h2>
					<p className={S.muted}>{c.subtitle}</p>
				</div>
			</div>
			<label className={S.switchRow}>
				<input type="checkbox" checked={on} onChange={(e) => setOn(e.target.checked)} />
				<span>
					<b>{on ? 'Switched on' : 'Switched off'}</b>
					<small>
						{a.id === 'chief_of_staff'
							? 'The Chief of Staff answers in chat'
							: 'The Chief of Staff may call this agent'}
					</small>
				</span>
			</label>
			{own ? (
				<>
					<fieldset className={S.pick}>
						<legend>
							Skills{' '}
							<small>
								{skills.length} / 5 · none chosen: its module&apos;s (
								{ed?.default_skills?.length ?? 0})
							</small>
						</legend>
						<div className={S.pickGrid}>
							{library.map((s) => (
								<label
									key={s.ref}
									className={skills.includes(s.name) ? S.pickOn : S.pickItem}
								>
									<input
										type="checkbox"
										checked={skills.includes(s.name)}
										disabled={!skills.includes(s.name) && skills.length >= 5}
										onChange={() => toggle(skills, setSkills, s.name, 5)}
									/>
									<span>
										{skillFull(s.name)}
										<small>
											{s.kind} · {s.source}
										</small>
									</span>
								</label>
							))}
						</div>
					</fieldset>
					<fieldset className={S.pick}>
						<legend>
							Tools <small>only its own; narrowed, never extended</small>
						</legend>
						<div className={S.pickGrid}>
							{own.map((t) => (
								<label
									key={t}
									className={tools.includes(t) ? S.pickOn : S.pickItem}
								>
									<input
										type="checkbox"
										checked={tools.includes(t)}
										onChange={() => toggle(tools, setTools, t)}
									/>
									<span>
										{words(t)}
										<small>
											{a.tools.find((x) => x.name === t)?.data ?? ''}
										</small>
									</span>
								</label>
							))}
						</div>
					</fieldset>
					<label className={S.field}>
						<span>
							Organisation instructions{' '}
							<small className={S.muted}>
								added after its own brief (at most 2,000 characters)
							</small>
						</span>
						<textarea
							value={extra}
							onChange={(e) => setExtra(e.target.value.slice(0, 2000))}
							rows={3}
							placeholder="For example: quote every figure in USD m with its period."
						/>
					</label>
				</>
			) : (
				<>
					{ed?.module_agents !== undefined ? (
						<label className={S.switchRow}>
							<input
								type="checkbox"
								checked={modulesOn}
								onChange={(e) => setModulesOn(e.target.checked)}
							/>
							<span>
								<b>Calls the agents of the modules switched on</b>
								<small>
									Besides its six specialists, the agents of the
									organisation&apos;s modules join its team
								</small>
							</span>
						</label>
					) : null}
					<small className={S.muted}>
						The Chief of Staff&apos;s own instructions and tools are the
						platform&apos;s; its limits are in the Chief of Staff settings.
					</small>
				</>
			)}
			{rt && runtime ? (
				<RuntimeEdit
					rt={rt}
					options={runtime}
					plugins={plugins}
					model={model}
					setModel={setModel}
					effort={effort}
					setEffort={setEffort}
					hosting={hosting}
					setHosting={setHosting}
					cost={cost}
					setCost={setCost}
					pluginsOff={pluginsOff}
					togglePlugin={(p) => toggle(pluginsOff, setPluginsOff, p)}
					hostRequests={hostRequests}
					toggleRequest={(h) => toggle(hostRequests, setHostRequests, h)}
				/>
			) : null}
			{rt ? <DataRightsPicker value={dataObjects} onChange={setDataObjects} /> : null}
			<VersionHistory subject={`agent:${a.id}`} />
			<label className={S.field}>
				<span>Reason (kept in the admin audit and as the version&apos;s message)</span>
				<textarea
					value={reason}
					onChange={(e) => setReason(e.target.value)}
					rows={2}
					placeholder="Why the change"
				/>
			</label>
			{error ? <p className={S.error}>{error}</p> : null}
			<div className={S.actions}>
				<button type="button" className={S.btn} onClick={onClose}>
					Cancel
				</button>
				<button
					type="button"
					className={S.btnMain}
					disabled={busy}
					onClick={() => void save()}
				>
					{busy ? 'Saving…' : 'Save changes'}
				</button>
			</div>
		</Popup>
	);
}

/** How an agent runs: model and effort (served by this platform's model gateway), hosting (a host the platform does not
 *  call is requested, never chosen), a daily cost limit and the connected plugins it may use. */
function RuntimeEdit({
	rt,
	options,
	plugins,
	model,
	setModel,
	effort,
	setEffort,
	hosting,
	setHosting,
	cost,
	setCost,
	pluginsOff,
	togglePlugin,
	hostRequests,
	toggleRequest,
}: {
	rt: AgentRuntime;
	options: RuntimeOptions;
	plugins: Plugin[];
	model: string;
	setModel: (v: string) => void;
	effort: string;
	setEffort: (v: string) => void;
	hosting: string;
	setHosting: (v: string) => void;
	cost: string;
	setCost: (v: string) => void;
	pluginsOff: string[];
	togglePlugin: (p: string) => void;
	hostRequests: string[];
	toggleRequest: (h: string) => void;
}) {
	const pluginName = (id: string) => plugins.find((p) => p.id === id)?.name ?? words(id);
	return (
		<>
			<fieldset className={S.pick}>
				<legend>
					Model <small>served by this platform&apos;s model gateway</small>
				</legend>
				<div className={S.pickGrid}>
					{options.models.map((m) => (
						<label key={m.id} className={model === m.id ? S.pickOn : S.pickItem}>
							<input
								type="radio"
								name="agent-model"
								checked={model === m.id}
								onChange={() => setModel(m.id)}
							/>
							<span>
								{m.id === 'default' ? 'Default' : m.label}
								<small>{m.id === 'default' ? m.label : 'Anthropic'}</small>
							</span>
						</label>
					))}
				</div>
			</fieldset>
			<fieldset className={S.pick}>
				<legend>
					Effort{' '}
					<small>
						default: the organisation&apos;s ({options.lead_effort}); more effort is
						slower and costs more
					</small>
				</legend>
				<div className={S.segment} role="radiogroup" aria-label="Effort">
					{options.efforts.map((e) => (
						<button
							key={e}
							type="button"
							role="radio"
							aria-checked={effort === e}
							className={effort === e ? S.segOn : S.seg}
							onClick={() => setEffort(e)}
						>
							{e === 'default' ? 'Default' : e[0]!.toUpperCase() + e.slice(1)}
						</button>
					))}
				</div>
			</fieldset>
			<fieldset className={S.pick}>
				<legend>
					Hosting{' '}
					<small>
						where the model runs; only a host this platform calls can be chosen
					</small>
				</legend>
				<div className={S.pickGrid}>
					{options.hosts.map((h) => {
						const on = h.status === 'connected';
						return (
							<div key={h.id} className={hosting === h.id ? S.pickOn : S.pickItem}>
								<label className={S.hostLabel}>
									<input
										type="radio"
										name="agent-hosting"
										checked={hosting === h.id}
										disabled={!on}
										onChange={() => setHosting(h.id)}
									/>
									<span>
										{h.name}
										<small>
											{h.models} · {h.residency}
										</small>
									</span>
								</label>
								{on ? (
									<span className={S.badgeOn}>Connected</span>
								) : (
									<button
										type="button"
										className={S.linkItem}
										title={`Connecting needs: ${h.needs.join('; ')}`}
										aria-pressed={hostRequests.includes(h.id)}
										onClick={() => toggleRequest(h.id)}
									>
										{hostRequests.includes(h.id)
											? 'Requested · withdraw'
											: 'Not configured · request'}
									</button>
								)}
							</div>
						);
					})}
				</div>
			</fieldset>
			<label className={S.field}>
				<span>
					Daily cost limit (USD){' '}
					<small className={S.muted}>
						0 = none of its own (the organisation&apos;s AI limit still applies) · spent
						today ${rt.spent_today_usd.toFixed(2)}, estimated; resets at 00:00 UTC
					</small>
				</span>
				<input
					type="number"
					min={0}
					max={options.max_daily_cost_usd}
					step={1}
					inputMode="numeric"
					value={cost}
					onChange={(e) => setCost(e.target.value)}
				/>
			</label>
			<fieldset className={S.pick}>
				<legend>
					Plugins{' '}
					<small>connected ones it uses; switching one off takes its tools away</small>
				</legend>
				<div className={S.pickGrid}>
					{rt.plugins.map((p) => (
						<label key={p} className={pluginsOff.includes(p) ? S.pickItem : S.pickOn}>
							<input
								type="checkbox"
								checked={!pluginsOff.includes(p)}
								onChange={() => togglePlugin(p)}
							/>
							<span>
								{pluginName(p)}
								<small>
									{(options.plugin_tools[p] ?? []).map(words).join(', ')}
								</small>
							</span>
						</label>
					))}
				</div>
				<small className={S.muted}>
					Outlook, SharePoint, Bloomberg and the other systems are requested on the
					Plugins tab; an agent can use one once it is connected.
				</small>
			</fieldset>
		</>
	);
}

const PLUGIN_STATUS: Record<Plugin['status'], string> = {
	connected: 'Connected',
	available: 'Available, switched off',
	requested: 'Requested',
	not_connected: 'Not connected',
};

/** A plugin: what agents could read and only draft, what connecting needs, the agents it would serve; an administrator
 *  requests a connection (or withdraws the request) with a reason — nothing here connects to the outside system. */
function PluginPreview({
	p,
	all,
	team,
	onAgent,
	onClose,
	onSaved,
}: {
	p: Plugin;
	all: Plugin[];
	team: Card[];
	onAgent: (key: string) => void;
	onClose: () => void;
	onSaved: () => void;
}) {
	const [reason, setReason] = useState('');
	const [error, setError] = useState('');
	const [busy, setBusy] = useState(false);
	const serves = team.filter((c) => p.agents.includes(c.team?.id ?? ''));
	const save = async (request: boolean) => {
		if (reason.trim().length < 5) {
			setError('Give a reason (at least 5 characters).');
			return;
		}
		const now = all.filter((x) => x.requested).map((x) => x.id);
		const next = request ? [...now, p.id] : now.filter((x) => x !== p.id);
		setBusy(true);
		const r = await fetch('/api/harness/v1/sidekick/settings', {
			method: 'PUT',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ changes: { 'plugins.requested': next }, reason }),
		});
		setBusy(false);
		if (!r.ok) {
			setError((await r.json().catch(() => ({}))).detail ?? 'Not saved');
			return;
		}
		onSaved();
	};
	return (
		<Popup label={`${p.name}: plugin`} onClose={onClose}>
			<p className={S.eyebrow}>Plugin</p>
			<div className={S.skillHead}>
				<span className={S.pluginLogo} aria-hidden="true">
					{p.name
						.split(/\s+/)
						.slice(0, 2)
						.map((w) => w[0]!.toUpperCase())
						.join('')}
				</span>
				<div>
					<small className={S.eyebrow}>
						{p.vendor} · {p.category}
					</small>
					<h2 className={S.previewName}>{p.name}</h2>
					<span className={p.status === 'connected' ? S.on : S.off}>
						<i aria-hidden="true" />
						{PLUGIN_STATUS[p.status]}
					</span>
				</div>
			</div>
			<p className={S.previewDesc}>{p.summary}</p>
			<div className={S.facts}>
				<Bullets
					icon="database"
					title="Agents could read"
					items={p.reads.map((x) => ({ label: x }))}
				/>
				<Bullets
					icon="edit"
					title="Agents could only draft"
					items={p.drafts.map((x) => ({
						label: x,
						sub: 'a person sends, books or approves it',
					}))}
					empty="Nothing: read only"
				/>
				<Bullets
					icon="shield"
					title="Connecting needs"
					items={p.needs.map((x) => ({ label: x }))}
				/>
				<Bullets
					icon="users"
					title="Agents it would serve"
					items={serves.map((u) => ({
						label: (
							<span className={S.agentItem}>
								<Figure id={u.figure} small size={26} />
								{u.title}
							</span>
						),
						sub: u.subtitle,
						onOpen: () => onAgent(u.key),
					}))}
				/>
			</div>
			{p.built ? (
				<small className={S.muted}>
					{p.status === 'connected'
						? 'The platform reaches it today; agents use it within their rights.'
						: 'The platform reaches it; it is switched off for this organisation.'}
				</small>
			) : (
				<>
					<small className={S.muted}>
						The connector is not built on this platform yet. A request is kept, with
						your reason, in the admin audit: it is the list of integrations to build and
						connect.
					</small>
					<label className={S.field}>
						<span>Reason (kept in the admin audit)</span>
						<textarea
							value={reason}
							onChange={(e) => setReason(e.target.value)}
							rows={2}
							placeholder={
								p.requested
									? 'Why the request is withdrawn'
									: 'What the team needs it for'
							}
						/>
					</label>
					{error ? <p className={S.error}>{error}</p> : null}
					<div className={S.actions}>
						<button
							type="button"
							className={p.requested ? S.btn : S.btnMain}
							disabled={busy}
							onClick={() => void save(!p.requested)}
						>
							{busy
								? 'Saving…'
								: p.requested
									? 'Withdraw the request'
									: 'Request connection'}
						</button>
					</div>
				</>
			)}
		</Popup>
	);
}

// ----------------------------------------------------------------------------------------------- the studio

export function AgentStudio() {
	const [tab, setTab] = useState<Tab>('modules');
	const [team, setTeam] = useState<TeamAgent[] | null>(null);
	const [teamNote, setTeamNote] = useState('');
	const [cat, setCat] = useState<Catalogue | null>(null);
	const [lib, setLib] = useState<Library | null>(null);
	const [plugins, setPlugins] = useState<Plugin[] | null>(null);
	const [runtimeOpts, setRuntimeOpts] = useState<RuntimeOptions | null>(null);
	const [runs, setRuns] = useState<Run[]>([]);
	const [error, setError] = useState('');
	const [tick, setTick] = useState(0);
	const [query, setQuery] = useState('');
	const [view, setView] = useState<View | null>(null);
	const [governance, setGovernance] = useState(false);

	useEffect(() => {
		let live = true;
		read<{ agents: TeamAgent[]; runtime?: RuntimeOptions; off?: boolean }>(
			'/api/harness/v1/sidekick/team',
		)
			.then((b) => {
				if (!live) return;
				setTeam(b.agents);
				setRuntimeOpts(b.runtime ?? null);
				setTeamNote(
					b.off ? 'The Chief of Staff runtime is not switched on on this server.' : '',
				);
			})
			.catch((e: Error) => {
				if (!live) return;
				setTeam([]);
				setTeamNote(plainError(e));
			});
		read<{ plugins: Plugin[] }>('/api/harness/v1/sidekick/plugins').then(
			(b) => live && setPlugins(b.plugins),
			() => live && setPlugins([]),
		);
		return () => {
			live = false;
		};
	}, [tick]);
	useEffect(() => {
		let live = true;
		// each part shows as soon as it arrives (the registry counts 30 days of runs and can be the slowest)
		read<Catalogue>('/api/admin/agents').then(
			(c) => live && setCat(c),
			(e: Error) => live && setError(plainError(e)),
		);
		read<Library>('/api/packs/admin/library').then(
			(l) => live && setLib(l),
			(e: Error) => live && setError(plainError(e)),
		);
		read<{ runs: Run[] }>('/api/agents/runs?limit=60').then(
			(r) => live && setRuns(r.runs),
			() => undefined,
		);
		return () => {
			live = false;
		};
	}, []);

	const caps = useMemo(
		() => new Map((lib?.capabilities ?? []).map((c) => [c.id, c.title])),
		[lib],
	);
	const toolTitles = useMemo(
		() =>
			new Map([
				...(lib?.tools ?? []).map((t) => [t.id, t.title] as const),
				...(lib?.capabilities ?? []).map((c) => [c.tool_id, c.title] as const),
			]),
		[lib],
	);
	const toolIds = useMemo(() => new Set((lib?.tools ?? []).map((t) => t.id)), [lib]);
	// a module agent that serves a team agent (the scenario chat is Youssef's) is that agent: its runs count on the
	// team agent's card and it has no card of its own (agents_registry.module_roster, the same set as Admin → Modules)
	const teamCards = useMemo(
		() =>
			(team ?? []).map((a) => {
				const c = teamCard(a, caps);
				const runtimes = (cat?.agents ?? []).filter((r) => r.serves === a.id);
				return runtimes.length
					? {
							...c,
							runs: c.runs + runtimes.reduce((n, r) => n + r.runs_30d, 0),
							tokens:
								c.tokens + runtimes.reduce((n, r) => n + (r.tokens_30d ?? 0), 0),
						}
					: c;
			}),
		[team, caps, cat],
	);
	// each registered agent a portrait of its own, in the order of their ids (stable; at most two agents share one)
	const regCards = useMemo(() => {
		const order = new Map(
			[...(cat?.agents ?? [])]
				.map((a) => a.id)
				.sort()
				.map((id, i) => [id, i] as const),
		);
		return (cat?.agents ?? [])
			.filter((a) => !a.serves)
			.map((a) => regCard(a, toolIds, portrait(order.get(a.id) ?? 0)));
	}, [cat, toolIds]);
	const chief = teamCards.find((c) => c.crown) ?? null;
	const specialists = teamCards.filter((c) => !c.crown);
	const functional = regCards.filter((c) => c.reg?.kind === 'default');
	// the Agent Store (owner, 20 Nov 2026): module by module in catalogue order, and inside a module feature by
	// feature (feature code), with the agents across the module first; the deprecated modules come last
	const modules = useMemo(() => {
		const all = [...specialists, ...regCards.filter((x) => x.reg?.kind === 'module')];
		const order = cat?.store_modules ?? [];
		const byId = new Map(order.map((m) => [m.id, m]));
		const nameOf = (id: string) =>
			byId.get(id)?.name ?? all.find((c) => c.storeModule === id)?.moduleTitle ?? id;
		// one agent per feature (owner, 20 Nov 2026), with the feature on the card; every agent of a module in one grid,
		// the feature agents in feature order first, then the ones that work across the module
		const working = all.filter((c) => c.status !== 'Deprecated');
		const active = [
			...new Set([...order.map((m) => m.id), ...working.map((c) => c.storeModule)]),
		]
			.map((id) => {
				const features = byId.get(id)?.features ?? [];
				const mine = working.filter((c) => c.storeModule === id);
				const perFeature = features
					.map((f): Card | null => {
						const c = mine.find((x) => x.storeFeature === f.code);
						return c ? { ...c, eyebrow: `${f.code} · ${f.name}` } : null;
					})
					.filter((c): c is Card => c !== null);
				// only one agent per feature (owner, 20 Nov 2026); the others are listed with the functional agents
				return {
					id,
					title: nameOf(id),
					status: 'active' as const,
					agents: perFeature,
				};
			})
			.filter((m) => m.agents.length);
		// the deprecated agents, folded by the module they came from
		const old = new Map<string, Card[]>();
		for (const c of all.filter((x) => x.status === 'Deprecated'))
			old.set(c.moduleId, [...(old.get(c.moduleId) ?? []), c]);
		const deprecated = [...old.entries()].map(([id, agents]) => ({
			id: `deprecated:${id}`,
			title: agents[0]!.moduleTitle,
			status: 'deprecated' as const,
			agents,
		}));
		return [...active, ...deprecated];
	}, [specialists, regCards, cat]);
	// the working agents of a module that are no feature's agent: they work across it, so they sit with the functional
	// agents (owner, 20 Nov 2026: "only one agent per feature")
	const across = useMemo(() => {
		const placed = new Set(modules.flatMap((m) => m.agents.map((c) => c.key)));
		return [...specialists, ...regCards.filter((x) => x.reg?.kind === 'module')].filter(
			(c) => c.status !== 'Deprecated' && !placed.has(c.key),
		);
	}, [modules, specialists, regCards]);
	// the functional agents in the same shape: the Chief of Staff, then the platform's agents by what they work on
	const functionalGroups = useMemo(() => {
		const by = new Map<string, Card[]>();
		for (const c of functional) {
			const k = c.reg?.feature ?? 'other';
			by.set(k, [...(by.get(k) ?? []), c]);
		}
		return [
			...(chief ? [{ key: 'chief', title: 'Executive orchestrator', agents: [chief] }] : []),
			...(across.length
				? [{ key: 'across', title: 'Across the modules', agents: across }]
				: []),
			...[...by.entries()]
				.sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]))
				.map(([k, agents]) => ({ key: k, title: FUNCTION_TITLE[k] ?? words(k), agents })),
		];
	}, [functional, chief, across]);
	const all = [...teamCards, ...regCards];
	const card = (key: string) => all.find((c) => c.key === key) ?? null;
	const skillOf = (name: string) =>
		lib?.skills.find((s) => s.name === name || s.ref === name) ?? null;
	const usersOf = (name: string) => teamCards.filter((c) => c.team?.skills.includes(name));
	const q = query.trim().toLowerCase();
	const match = (...xs: (string | undefined)[]) =>
		!q || xs.some((x) => (x ?? '').toLowerCase().includes(q));
	// opening a skill or a tool from another pop-up remembers it for Back
	const openSkill = (name: string) => setView({ kind: 'skill', name, back: view });
	const openTool = (key: string) => setView({ kind: 'tool', key, back: view });
	const openAgent = (key: string) => setView({ kind: 'agent', key });
	// ?agent=<name or key> opens that agent's passport (owner, 20 Nov 2026: Admin → Modules links an agent here), once
	const deepLinked = useRef(false);
	useEffect(() => {
		if (deepLinked.current || !all.length) return;
		const want = new URLSearchParams(window.location.search).get('agent')?.toLowerCase();
		if (!want) return;
		const c = all.find((x) => x.key.toLowerCase() === want || x.title.toLowerCase() === want);
		if (!c) return;
		deepLinked.current = true;
		setView({ kind: 'profile', key: c.key });
		// runs again only when the list of agents grows (it loads in parts); the ref keeps it to one opening
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [all.length]);

	const TABS: [Tab, string, number | null][] = [
		// the module agents first (owner, 20 Nov 2026)
		['modules', 'Module agents', modules.reduce((s, m) => s + m.agents.length, 0)],
		['functional', 'Functional agents', functional.length + across.length + (chief ? 1 : 0)],
		['tools', 'Tools', null],
		['skills', 'Skills', null],
		[
			'plugins',
			'Plugins',
			plugins ? plugins.filter((p) => p.status === 'connected').length : null,
		],
	];
	const grid = (cards: Card[]) => (
		<div className={S.grid}>
			{cards.map((c) => (
				<AgentCard key={c.key} c={c} onOpen={() => openAgent(c.key)} />
			))}
		</div>
	);
	const current = view && 'key' in view && view.kind !== 'tool' ? card(view.key) : null;

	return (
		<div className={S.studio}>
			<header className={S.head}>
				<span className={S.headIcon}>
					<Icon name="sparkles" size={24} />
				</span>
				<div>
					<small className={S.eyebrow}>Frontier Finance / Admin</small>
					<h1 className={S.title}>Agent Store</h1>
					<p className={S.muted}>
						Configure {cat ? `${cat.organisation}’s` : 'your'} AI workforce and its
						trusted capabilities.
					</p>
				</div>
				<button type="button" className={S.govBtn} onClick={() => setGovernance(true)}>
					<Icon name="shield" size={14} /> Registry &amp; prompt governance
				</button>
			</header>
			<nav className={S.tabs} role="tablist" aria-label="Agent Store">
				{TABS.map(([k, label, n]) => (
					<button
						key={k}
						type="button"
						role="tab"
						aria-selected={tab === k}
						className={tab === k ? S.tabOn : S.tab}
						onClick={() => {
							setTab(k);
							setQuery('');
						}}
					>
						{label}
						{n !== null ? <span className={S.count}>{n}</span> : null}
					</button>
				))}
			</nav>
			{error ? <p className={S.error}>{error}</p> : null}
			{cat && cat.unregistered_runs_30d > 0 ? (
				<p className={S.error}>
					{cat.unregistered_runs_30d} model calls in 30 days came from code no registered
					agent claims (ai_agent_run, agent “unregistered”).
				</p>
			) : null}

			<section className={S.body} aria-live="polite">
				{tab === 'modules' ? (
					<>
						<div className={S.sectionHead}>
							<h2>Module agents</h2>
							<p className={S.muted}>
								Module by module, one agent per feature, the feature on its card.
								The agents that work across a module are with the functional agents;
								the ones still to be built are marked Coming soon.
							</p>
						</div>
						{team === null && !cat ? <div className={S.skeleton} /> : null}
						{modules.map((m) => {
							const body = (
								<>
									<header className={S.divider}>
										<h3>
											{m.title}
											{m.status === 'deprecated' ? (
												<span className={S.statusTag}> Deprecated</span>
											) : null}
										</h3>
										<small>
											{m.agents.length}{' '}
											{m.agents.length === 1 ? 'agent' : 'agents'} ·{' '}
											{m.agents.filter((a) => a.status === 'On').length}{' '}
											working · {m.agents.reduce((s, a) => s + a.runs, 0)}{' '}
											runs in 30 days
										</small>
									</header>
									{grid(m.agents)}
								</>
							);
							return m.status === 'deprecated' ? (
								<details
									key={m.id}
									className={S.moduleSection}
									aria-label={m.title}
								>
									<summary className={S.deprecatedSummary}>
										{m.title} · deprecated · {m.agents.length}{' '}
										{m.agents.length === 1 ? 'agent' : 'agents'}
									</summary>
									{body}
								</details>
							) : (
								<section
									key={m.id}
									className={S.moduleSection}
									aria-label={m.title}
								>
									{body}
								</section>
							);
						})}
					</>
				) : null}

				{tab === 'functional' ? (
					<>
						<div className={S.sectionHead}>
							<h2>Functional agents</h2>
							<p className={S.muted}>
								The agents every organisation has: the Chief of Staff on top, then
								the platform&apos;s own for chat, data questions, analysis and
								reports.
							</p>
						</div>
						<label className={S.search}>
							<Icon name="search" size={14} />
							<input
								value={query}
								onChange={(e) => setQuery(e.target.value)}
								placeholder="Search functional agents"
								aria-label="Search functional agents"
							/>
						</label>
						{team === null && !cat ? <div className={S.skeleton} /> : null}
						{!chief && teamNote ? <p className={S.muted}>{teamNote}</p> : null}
						{/* the same shape as the module agents (owner, 20 Nov 2026): a section per group, a grid of cards */}
						{functionalGroups.map((g) => {
							const shown = g.agents.filter((c) =>
								match(c.title, c.subtitle, c.description),
							);
							return shown.length ? (
								<section
									key={g.key}
									className={S.moduleSection}
									aria-label={g.title}
								>
									<header className={S.divider}>
										<h3>{g.title}</h3>
										<small>
											{shown.length} {shown.length === 1 ? 'agent' : 'agents'}{' '}
											· {shown.reduce((s, a) => s + a.runs, 0)} runs in 30
											days
										</small>
									</header>
									{grid(shown)}
								</section>
							) : null;
						})}
					</>
				) : null}

				{tab === 'tools' ? (
					<>
						<div className={S.sectionHead}>
							<h2>Tools library</h2>
							<p className={S.muted}>
								What agents may use: the Chief of Staff&apos;s capabilities and the
								platform&apos;s tools, each with its authority. Select one for who
								uses it.
							</p>
						</div>
						<label className={S.search}>
							<Icon name="search" size={14} />
							<input
								value={query}
								onChange={(e) => setQuery(e.target.value)}
								placeholder="Search tools"
								aria-label="Search tools"
							/>
						</label>
						<div className={S.libGrid}>
							{[
								...(lib?.capabilities ?? []).map((c) => ({
									key: `cap:${c.id}`,
									title: c.title,
									text: c.what,
									authority: c.authority,
									where: 'Chief of Staff and its team',
									on: true,
									users: teamCards.filter((x) =>
										x.team?.tools.some((t) => t.capability === c.id),
									).length,
									noun: 'agent',
								})),
								...(lib?.tools ?? []).map((t) => ({
									key: `tool:${t.id}`,
									title: t.title,
									text: t.description,
									authority: t.authority,
									where: t.where ?? '',
									on: t.enabled,
									users: (lib?.skills ?? []).filter((s) => s.tools.includes(t.id))
										.length,
									noun: 'skill',
								})),
							]
								.filter((x) => match(x.title, x.text))
								.map((x) => (
									<button
										key={x.key}
										type="button"
										className={S.libCard}
										onClick={() =>
											setView({ kind: 'tool', key: x.key, back: null })
										}
									>
										<span className={S.libIcon}>
											<Icon name="wrench" />
										</span>
										<b>{x.title}</b>
										<p>{x.text}</p>
										<span className={S.libFoot}>
											<span className={S.badge}>{x.authority}</span>
											<small>
												{x.on ? x.where || 'Available' : 'Switched off'}
											</small>
											<small>
												{x.users} {x.users === 1 ? x.noun : `${x.noun}s`}
											</small>
										</span>
									</button>
								))}
						</div>
						<ComingSoon items={lib?.coming_soon?.tools ?? []} icon="wrench" />
					</>
				) : null}

				{tab === 'skills' ? (
					<>
						<div className={S.sectionHead}>
							<h2>Skills library</h2>
							<p className={S.muted}>
								How agents write and analyse: the organisation&apos;s skills,
								built-in and its own. Select one for its exact text, its tools and
								who uses it.
							</p>
						</div>
						<label className={S.search}>
							<Icon name="search" size={14} />
							<input
								value={query}
								onChange={(e) => setQuery(e.target.value)}
								placeholder="Search skills"
								aria-label="Search skills"
							/>
						</label>
						<div className={S.libGrid}>
							{(lib?.skills ?? [])
								.filter((s) => match(s.name, s.body, s.source))
								.map((s) => (
									<button
										key={s.ref}
										type="button"
										className={S.libCard}
										onClick={() =>
											setView({ kind: 'skill', name: s.name, back: null })
										}
									>
										<span className={S.libIcon}>
											<Icon name="book" />
										</span>
										<b>{skillFull(s.name)}</b>
										<p>{s.body}</p>
										<span className={S.libFoot}>
											<span className={S.badge}>{s.kind}</span>
											<small>{s.source}</small>
											<small className={S.explore}>
												Quick preview <Icon name="right" size={12} />
											</small>
										</span>
									</button>
								))}
						</div>
						<ComingSoon items={lib?.coming_soon?.skills ?? []} icon="book" />
					</>
				) : null}
				{tab === 'plugins' ? (
					<>
						<div className={S.sectionHead}>
							<h2>Plugins</h2>
							<p className={S.muted}>
								The systems the Chief of Staff and its team could work with: what
								each would let them read, what they could only draft, and what
								connecting it needs. Connected only where the platform reaches it
								today; any other an administrator can request.
							</p>
						</div>
						{plugins === null ? <div className={S.skeleton} /> : null}
						{[...new Set((plugins ?? []).map((p) => p.category))].map((cat) => (
							<section key={cat} className={S.moduleSection} aria-label={cat}>
								<header className={S.divider}>
									<h3>{cat}</h3>
									<small>
										{(plugins ?? []).filter((p) => p.category === cat).length}{' '}
										plugins
									</small>
								</header>
								<div className={S.libGrid}>
									{(plugins ?? [])
										.filter((p) => p.category === cat)
										.map((p) => (
											<button
												key={p.id}
												type="button"
												className={S.libCard}
												onClick={() =>
													setView({ kind: 'plugin', id: p.id })
												}
												aria-label={`${p.name}: ${PLUGIN_STATUS[p.status]}`}
											>
												<span className={S.pluginLogo} aria-hidden="true">
													{p.name
														.split(/\s+/)
														.slice(0, 2)
														.map((w) => w[0]!.toUpperCase())
														.join('')}
												</span>
												<b>{p.name}</b>
												<p>{p.summary}</p>
												<span className={S.libFoot}>
													<span
														className={
															p.status === 'connected'
																? S.badgeOn
																: p.status === 'requested'
																	? S.badgeReq
																	: S.badge
														}
													>
														{PLUGIN_STATUS[p.status]}
													</span>
													<small>{p.vendor}</small>
													<span className={S.faces}>
														{teamCards
															.filter((c) =>
																p.agents.includes(c.team?.id ?? ''),
															)
															.slice(0, 4)
															.map((c) => (
																<Figure
																	key={c.key}
																	id={c.figure}
																	small
																	size={22}
																/>
															))}
													</span>
												</span>
											</button>
										))}
								</div>
							</section>
						))}
					</>
				) : null}
			</section>

			<p className={S.note}>
				<Icon name="shield" size={14} /> Agents research and prepare proposals;
				authoritative financial approval always belongs to authorized people.
			</p>

			{current && view?.kind === 'agent' ? (
				<AgentPreview
					c={current}
					onClose={() => setView(null)}
					onSkill={openSkill}
					onTool={openTool}
					onProfile={() => setView({ kind: 'profile', key: current.key })}
					onEdit={current.team ? () => setView({ kind: 'edit', key: current.key }) : null}
				/>
			) : null}
			{current && view?.kind === 'profile' ? (
				<Profile
					c={current}
					runs={runs}
					onSkill={openSkill}
					onTool={openTool}
					onClose={() => setView(null)}
				/>
			) : null}
			{current && view?.kind === 'edit' ? (
				<EditAgent
					c={current}
					library={(lib?.skills ?? []).filter((x) => x.status === 'built-in')}
					runtime={runtimeOpts}
					plugins={plugins ?? []}
					onClose={() =>
						setView(current.crown ? null : { kind: 'agent', key: current.key })
					}
					onSaved={() => {
						setView(null);
						setTick((t) => t + 1);
					}}
				/>
			) : null}
			{view?.kind === 'skill' ? (
				<SkillPreview
					skill={skillOf(view.name)}
					name={view.name}
					tools={toolTitles}
					users={usersOf(view.name)}
					onTool={openTool}
					onAgent={openAgent}
					onClose={() => setView(null)}
					onBack={view.back ? () => setView(view.back) : null}
				/>
			) : null}
			{view?.kind === 'tool' ? (
				<ToolPreview
					toolKey={view.key}
					lib={lib}
					team={teamCards}
					onAgent={openAgent}
					onSkill={openSkill}
					onClose={() => setView(null)}
					onBack={view.back ? () => setView(view.back) : null}
				/>
			) : null}
			{view?.kind === 'plugin' && plugins
				? (() => {
						const p = plugins.find((x) => x.id === view.id);
						return p ? (
							<PluginPreview
								p={p}
								all={plugins}
								team={teamCards}
								onAgent={openAgent}
								onClose={() => setView(null)}
								onSaved={() => setTick((t) => t + 1)}
							/>
						) : null;
					})()
				: null}
			{governance ? (
				<Popup
					label="Registry and prompt governance"
					onClose={() => setGovernance(false)}
					wide
				>
					<p className={S.eyebrow}>Registry &amp; prompt governance</p>
					<h2 className={S.previewName}>
						The accountable agents and their prompt bundles
					</h2>
					<AgentRegistry />
					<PinnedRuns />
				</Popup>
			) : null}
		</div>
	);
}
