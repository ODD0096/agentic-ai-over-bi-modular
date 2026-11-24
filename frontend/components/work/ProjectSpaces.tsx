'use client';

/* ProjectSpaces (owner, 12 Nov 2026): the projects page as spaces where planning work happens together. A filter
   bar (search, mine or all, status, workflow, at risk, sort, count, grid or list), and one glass card per space:
   icon, name, owner and workflow, status, description, the stage line with its gates and roles, and a footer with
   the open tasks, the people and how far the stages are. Every figure is a row of the projects API or a stated
   count of its stages. */

import Link from 'next/link';
import { useMemo, useState } from 'react';
import { useSession } from '@/auth/auth-client';
import { StageLine } from './Stages';
import type { Project, ProcessSummary, Stage } from './types';
import { moduleName, personName } from './ui';
import s from './projectSpaces.module.css';

type Space = {
	key: string;
	href: string;
	title: string;
	owner: string;
	ownerId: string | null;
	workflow: string | null;
	/** the process whose steps the card's line shows (a workspace can run several) */
	lead: string | null;
	description?: string;
	health: string;
	stages: Stage[];
	open: number;
	members: { id: string; name: string }[];
	people: number;
	updated: string;
};

const STATUS: Record<string, string> = {
	active: 'Active',
	blocked: 'At risk',
	completed: 'Completed',
};
const SORTS = { updated: 'Recently updated', name: 'Name', open: 'Most open tasks' } as const;
type SortKey = keyof typeof SORTS;

function initials(name: string): string {
	const parts = name.trim().split(/\s+/).filter(Boolean);
	return (
		(parts[0]?.[0] ?? '?') + (parts.length > 1 ? parts[parts.length - 1][0] : '')
	).toUpperCase();
}

/** how far the stages are: done stages of all stages (a count, stated on the bar's tooltip) */
function progress(stages: Stage[]): { pct: number; done: number; total: number } {
	const total = stages.length;
	const done = stages.filter((x) => x.state === 'done').length;
	return { pct: total ? Math.round((done / total) * 100) : 0, done, total };
}

function SpaceIcon() {
	return (
		<span className={s.icon} aria-hidden>
			<svg
				viewBox="0 0 24 24"
				width="22"
				height="22"
				fill="none"
				stroke="currentColor"
				strokeWidth="1.5"
			>
				<path d="M12 3 3 7.5 12 12l9-4.5L12 3Z" strokeLinejoin="round" />
				<path d="m3 12 9 4.5 9-4.5" strokeLinejoin="round" />
				<path d="m3 16.5 9 4.5 9-4.5" strokeLinejoin="round" />
			</svg>
		</span>
	);
}

function SpaceCard({ sp, list }: { sp: Space; list: boolean }) {
	const p = progress(sp.stages);
	const shown = sp.members.slice(0, 2);
	const more = Math.max(0, sp.people - shown.length);
	return (
		<Link href={sp.href} className={`${s.card} ${list ? s.cardList : ''}`}>
			<div className={s.head}>
				<SpaceIcon />
				<div className={s.headText}>
					<b className={s.title} data-no-translate>
						{sp.title}
					</b>
					<span className={s.sub} data-no-translate>
						{[sp.owner, sp.workflow].filter(Boolean).join(' · ')}
					</span>
				</div>
				<span className={`${s.status} ${s[`st_${sp.health}`] ?? ''}`}>
					<i aria-hidden />
					{STATUS[sp.health] ?? sp.health}
				</span>
			</div>
			{sp.description && !list ? (
				<p className={s.desc} data-no-translate>
					{sp.description}
				</p>
			) : null}
			{sp.stages.length ? (
				<div className={s.stages}>
					{sp.lead && sp.lead !== sp.title ? (
						<span className={s.sub} data-no-translate>
							Steps of {sp.lead}
						</span>
					) : null}
					<StageLine stages={sp.stages} />
				</div>
			) : (
				<p className={s.desc}>No process started in it yet.</p>
			)}
			<div className={s.foot}>
				<span className={s.tasks}>
					<svg
						viewBox="0 0 20 20"
						width="18"
						height="18"
						fill="none"
						stroke="currentColor"
						strokeWidth="1.4"
						aria-hidden
					>
						<rect x="3" y="3.5" width="14" height="13" rx="3" />
						<path
							d="m7 10 2.2 2.2L13.5 8"
							strokeLinecap="round"
							strokeLinejoin="round"
						/>
					</svg>
					{sp.open} open task{sp.open === 1 ? '' : 's'}
				</span>
				<span
					className={s.people}
					aria-label={`${sp.people} ${sp.people === 1 ? 'person' : 'people'}`}
				>
					{shown.map((m, i) => (
						<span
							key={m.id}
							className={`${s.avatar} ${i === 0 ? s.avatarLead : ''}`}
							title={m.name}
							data-no-translate
						>
							{initials(m.name)}
						</span>
					))}
					{more > 0 ? <span className={s.avatar}>+{more}</span> : null}
				</span>
				{p.total ? (
					<span
						className={s.progress}
						title={`${p.done} of the ${p.total} steps of ${sp.lead ?? 'its process'} are done (${p.pct}%)`}
						aria-label={`${p.done} of ${p.total} steps done`}
					>
						<span className={s.track}>
							<span style={{ width: `${p.pct}%` }} />
						</span>
						{/* what the share is of, on its face (screen audit 20 Nov 2026: "33% complete" of what?) */}
						<span className={s.pct}>
							{p.done} of {p.total} steps done
						</span>
					</span>
				) : null}
			</div>
		</Link>
	);
}

export function ProjectSpacesBoard({
	projects,
	loose,
}: {
	projects: Project[];
	loose: ProcessSummary[];
}) {
	const { data: session } = useSession();
	const me = session?.user?.id ?? null;
	const [q, setQ] = useState('');
	const [scope, setScope] = useState<'all' | 'mine'>('all');
	const [status, setStatus] = useState<'any' | 'active' | 'blocked' | 'completed'>('any');
	const [flow, setFlow] = useState('all');
	const [riskOnly, setRiskOnly] = useState(false);
	const [sort, setSort] = useState<SortKey>('updated');
	const [list, setList] = useState(false);

	const spaces: Space[] = useMemo(
		() => [
			...projects.map((p, i) => ({
				key: p.id,
				href: `/projects/${p.id}`,
				title: p.name,
				owner: personName(p.owner, 'Someone'),
				ownerId: p.owner_id,
				workflow: p.lead_process?.template ?? null,
				lead: p.lead_process?.title ?? null,
				description: p.description,
				health: p.health,
				stages: p.stages,
				open: p.stats.open,
				members: p.members ?? [],
				people: p.people,
				updated: p.updated_at ?? String(1e6 - i),
			})),
			...loose.map((p, i) => ({
				key: p.id,
				href: `/processes/${p.id}`,
				title: p.title,
				owner: p.module_id ? moduleName(p.module_id) : 'Process',
				ownerId: null,
				workflow: `${p.template_title} v${p.version}`,
				lead: null,
				health: p.health,
				stages: p.stages,
				open: p.open_items,
				members: [],
				people: p.people,
				updated: String(-i),
			})),
		],
		[projects, loose],
	);
	const flows = useMemo(
		() => [...new Set(spaces.map((x) => x.workflow).filter(Boolean) as string[])].sort(),
		[spaces],
	);
	const atRisk = spaces.filter((x) => x.health === 'blocked').length;
	const shown = useMemo(() => {
		const needle = q.trim().toLowerCase();
		const out = spaces.filter(
			(x) =>
				(!needle ||
					`${x.title} ${x.description ?? ''} ${x.owner}`
						.toLowerCase()
						.includes(needle)) &&
				(scope === 'all' ||
					(me && x.ownerId === me) ||
					x.members.some((m) => m.id === me)) &&
				(status === 'any' || x.health === status) &&
				(flow === 'all' || x.workflow === flow) &&
				(!riskOnly || x.health === 'blocked'),
		);
		if (sort === 'name') out.sort((a, b) => a.title.localeCompare(b.title));
		else if (sort === 'open') out.sort((a, b) => b.open - a.open);
		return out;
	}, [spaces, q, scope, me, status, flow, riskOnly, sort]);

	return (
		<>
			<div className={s.bar} role="search">
				<label className={s.search}>
					<svg
						viewBox="0 0 20 20"
						width="16"
						height="16"
						fill="none"
						stroke="currentColor"
						strokeWidth="1.6"
						aria-hidden
					>
						<circle cx="9" cy="9" r="5.5" />
						<path d="m13.2 13.2 3.3 3.3" strokeLinecap="round" />
					</svg>
					<input
						value={q}
						onChange={(e) => setQ(e.target.value)}
						placeholder="Search workspaces"
						aria-label="Search workspaces"
					/>
				</label>
				<select
					className={`${s.pill} ${s.pillOn}`}
					value={scope}
					onChange={(e) => setScope(e.target.value as 'all' | 'mine')}
					aria-label="Whose"
				>
					<option value="all">All workspaces</option>
					<option value="mine">Mine</option>
				</select>
				<select
					className={s.pill}
					value={status}
					onChange={(e) => setStatus(e.target.value as typeof status)}
					aria-label="Status"
				>
					<option value="any">Any status</option>
					<option value="active">Active</option>
					<option value="blocked">At risk</option>
					<option value="completed">Completed</option>
				</select>
				<select
					className={s.pill}
					value={flow}
					onChange={(e) => setFlow(e.target.value)}
					aria-label="Workflow"
				>
					<option value="all">All workflows</option>
					{flows.map((f) => (
						<option key={f} value={f}>
							{f}
						</option>
					))}
				</select>
				<button
					type="button"
					className={`${s.risk} ${riskOnly ? s.riskOn : ''}`}
					aria-pressed={riskOnly}
					title="At risk: a workspace with a blocked task or a blocked step"
					onClick={() => setRiskOnly((x) => !x)}
				>
					At risk <span className={s.count}>{atRisk}</span>
				</button>
				<span className={s.grow} />
				<label className={s.sort}>
					Sort:
					<select
						value={sort}
						onChange={(e) => setSort(e.target.value as SortKey)}
						aria-label="Sort"
					>
						{Object.entries(SORTS).map(([k, v]) => (
							<option key={k} value={k}>
								{v}
							</option>
						))}
					</select>
				</label>
				<span className={s.total}>
					{shown.length} workspace{shown.length === 1 ? '' : 's'}
				</span>
				<span className={s.view} role="radiogroup" aria-label="View">
					<button
						type="button"
						role="radio"
						aria-checked={!list}
						aria-label="Grid"
						className={!list ? s.viewOn : ''}
						onClick={() => setList(false)}
					>
						<svg
							viewBox="0 0 20 20"
							width="16"
							height="16"
							fill="currentColor"
							aria-hidden
						>
							<rect x="3" y="3" width="6" height="6" rx="1.6" />
							<rect x="11" y="3" width="6" height="6" rx="1.6" />
							<rect x="3" y="11" width="6" height="6" rx="1.6" />
							<rect x="11" y="11" width="6" height="6" rx="1.6" />
						</svg>
					</button>
					<button
						type="button"
						role="radio"
						aria-checked={list}
						aria-label="List"
						className={list ? s.viewOn : ''}
						onClick={() => setList(true)}
					>
						<svg
							viewBox="0 0 20 20"
							width="16"
							height="16"
							fill="none"
							stroke="currentColor"
							strokeWidth="1.6"
							aria-hidden
						>
							<path d="M4 6h12M4 10h12M4 14h12" strokeLinecap="round" />
						</svg>
					</button>
				</span>
			</div>
			<div className={`${s.grid} ${list ? s.gridList : ''}`}>
				{shown.map((sp) => (
					<SpaceCard key={sp.key} sp={sp} list={list} />
				))}
				{!shown.length && spaces.length ? (
					<p className={s.none}>No workspace matches these filters.</p>
				) : null}
			</div>
		</>
	);
}
