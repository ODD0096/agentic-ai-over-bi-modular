'use client';

/* Work: every piece of work you may see, from every module, as a board or a list (spec §3.2). A drag is a request:
   the board asks the API to move the item, and only the moves the API allows for this person and this item are
   offered (allowed_actions); a step of a process completes in the Cockpit, never by a drag. Legacy agent tasks and
   automated reports show here once, and open in their own screens. */

import {
	DndContext,
	KeyboardSensor,
	PointerSensor,
	TouchSensor,
	useDraggable,
	useDroppable,
	useSensor,
	useSensors,
	type DragEndEvent,
} from '@dnd-kit/core';
import { CSS } from '@dnd-kit/utilities';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { itemTitle } from '@/components/home/titles';
import { ApprovalFactsView, DecideInPlace } from './ApprovalPanel';
import { CockpitHost, useCockpit } from './Cockpit';
import { workApi } from './api';
import { NewItemDialog } from './NewItemDialog';
import type { ItemList, State, WorkItem } from './types';
import {
	Avatar,
	ErrorBox,
	PageHeader,
	PriorityText,
	ReadinessBadge,
	ReasonDialog,
	StateBadge,
	day,
	displayTitle,
	moduleName,
	TYPE_LABEL,
} from './ui';
import styles from './work.module.css';

type View = 'board' | 'list';
const SCOPES: [string, string][] = [
	['mine', 'Mine'],
	['team', 'Team'],
	['delegated', 'Delegated'],
	['agents', 'Agent work'],
];

/* The board's lanes follow who acts now, not a backlog (owner, 12 Nov 2026: "the agents do the job automatically"):
   the agent preparing it, you, someone else, or nobody any more. The item's own state stays a small line on the card.
   `targets` are the states a drop into the lane may ask for, in order of preference; the agent's lane takes none,
   and a drop is only offered where the API allows that move for this person and item (allowed_actions). */
type Lane = { id: string; label: string; hint: string; targets: State[] };
const LANES: Lane[] = [
	{
		id: 'agent',
		label: 'Agent preparing',
		hint: 'An agent is gathering the evidence and options.',
		targets: [],
	},
	{
		id: 'you',
		label: 'Needs you',
		hint: 'Prepared, or nothing to prepare: yours to act on.',
		targets: ['IN_PROGRESS', 'READY', 'IN_REVIEW'],
	},
	{
		id: 'waiting',
		label: 'Waiting',
		hint: 'Blocked, or waiting on someone else.',
		targets: ['WAITING_INPUT', 'BLOCKED'],
	},
	{ id: 'done', label: 'Done', hint: 'Completed or canceled.', targets: ['COMPLETED'] },
];

function laneOf(item: WorkItem): string {
	if (item.state === 'COMPLETED' || item.state === 'CANCELED') return 'done';
	if (item.readiness === 'queued' || item.readiness === 'preparing') return 'agent';
	if (item.state === 'BLOCKED' || item.state === 'WAITING_INPUT') return 'waiting';
	return 'you';
}

function moveTarget(item: WorkItem, lane: Lane): State | null {
	const allowed = item.allowed_actions
		.filter((a) => a.startsWith('move:'))
		.map((a) => a.slice(5) as State);
	return lane.targets.find((s) => allowed.includes(s)) ?? null;
}

const typeAndModule = (it: WorkItem): string =>
	[TYPE_LABEL[it.type] ?? it.type, moduleName(it.module_id)].filter(Boolean).join(' · ');

function Card({
	item,
	onOpen,
	onChanged,
}: {
	item: WorkItem;
	onOpen: (id: string) => void;
	onChanged: () => void;
}) {
	const done = item.state === 'COMPLETED' || item.state === 'CANCELED';
	// an approval reads as what is asked (the subject), with the step it waits at above it: the step name is the
	// same on every request of one process ("CFO approval above 10 M · …"; screen audit 20 Nov 2026)
	const t = itemTitle(item.title);
	const a = item.approval;
	const decidable =
		!!a && item.state === 'AWAITING_APPROVAL' && item.allowed_actions.includes('decide');
	// never dragged out of the agent's lane: the agent is still preparing it
	const draggable =
		laneOf(item) !== 'agent' && item.allowed_actions.some((a) => a.startsWith('move:'));
	const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
		id: item.id,
		disabled: !draggable,
	});
	return (
		<div
			ref={setNodeRef}
			style={{ transform: CSS.Translate.toString(transform) }}
			className={`${styles.card} ${isDragging ? styles.cardDragging : ''}`}
			{...listeners}
			{...attributes}
			role="button"
			tabIndex={0}
			aria-roledescription={draggable ? 'draggable work item' : 'work item'}
			aria-label={`${displayTitle(item.title)}, ${item.state_label}`}
			onClick={() => onOpen(item.id)}
			onKeyDown={(e) => {
				if (e.key === 'Enter') onOpen(item.id);
				listeners?.onKeyDown?.(e);
			}}
		>
			<span className={styles.cardMeta}>
				<span>{typeAndModule(item)}</span>
				{a && t.subject ? <span data-no-translate>· {t.title}</span> : null}
				{item.legacy && <span>· Legacy</span>}
			</span>
			<span className={styles.cardTitle} data-no-translate>
				{a && t.subject ? t.subject : displayTitle(item.title)}
			</span>
			{a && !done ? <ApprovalFactsView a={a} compact /> : null}
			<span className={styles.cardMeta}>
				<StateBadge item={item} />
				<ReadinessBadge readiness={item.readiness} />
				<PriorityText item={item} />
			</span>
			{item.blocked_reason && item.state === 'BLOCKED' && (
				<span className={styles.blocked}>{item.blocked_reason}</span>
			)}
			<span className={styles.spread}>
				<span className={styles.cardMeta}>
					{/* a due date is for open work; a done card says when it was done */}
					{done ? (
						item.completed_at ? (
							<span>Done {day(item.completed_at)}</span>
						) : null
					) : (
						item.due_at && <span>Due {day(item.due_at)}</span>
					)}
					{item.rank_reasons.some((r) => r.startsWith('Overdue')) && (
						<span className={styles.status}>
							<span className={`${styles.statusDot} ${styles.dotBad}`} aria-hidden />
							Overdue
						</span>
					)}
				</span>
				{item.human_owner_id ? (
					<Avatar person={item.owner} id={item.human_owner_id} />
				) : item.assignee_role ? (
					<span className={styles.small}>Team queue</span>
				) : null}
			</span>
			{decidable ? (
				<DecideInPlace
					itemId={item.id}
					version={item.version}
					routes={a!.routes}
					onDone={onChanged}
				/>
			) : null}
		</div>
	);
}

function ColumnView({
	col,
	items,
	onOpen,
	onChanged,
}: {
	col: Lane;
	items: WorkItem[];
	onOpen: (id: string) => void;
	onChanged: () => void;
}) {
	const locked = col.targets.length === 0;
	const { setNodeRef, isOver } = useDroppable({ id: col.id, disabled: locked });
	return (
		<section
			ref={setNodeRef}
			className={`${styles.column} ${isOver ? styles.columnOver : ''} ${locked ? styles.columnLocked : ''}`}
			aria-label={col.label}
		>
			<header className={styles.columnHead}>
				<span>{col.label}</span>
				<span className={styles.count}>{items.length}</span>
			</header>
			<p className={styles.laneHint}>{col.hint}</p>
			{items.map((it) => (
				<Card key={it.id} item={it} onOpen={onOpen} onChanged={onChanged} />
			))}
		</section>
	);
}

export function WorkBoard() {
	const router = useRouter();
	const pathname = usePathname();
	const search = useSearchParams();
	const [scope, setScope] = useState(search.get('scope') ?? 'mine');
	const [view, setView] = useState<View>((search.get('view') as View) ?? 'board');
	const [module, setModule] = useState(search.get('module') ?? '');
	const [readiness, setReadiness] = useState(search.get('readiness') ?? '');
	const [state, setState] = useState(search.get('state') ?? '');
	const [q, setQ] = useState('');
	const [data, setData] = useState<ItemList | null>(null);
	const [error, setError] = useState<unknown>(null);
	const [notice, setNotice] = useState<string | null>(null);
	const [creating, setCreating] = useState(false);
	const [pending, setPending] = useState<{ item: WorkItem; to: State } | null>(null);

	const load = useCallback(() => {
		workApi
			.list({ scope, module, readiness, state, q })
			.then((d) => {
				setData(d);
				setError(null);
			})
			.catch(setError);
	}, [scope, module, readiness, state, q]);

	useEffect(() => {
		load();
		const t = setInterval(load, 20_000);
		return () => clearInterval(t);
	}, [load]);

	// the filters live in the URL next to the Cockpit pop-up's own parameters, which they leave alone
	useEffect(() => {
		const p = new URLSearchParams(window.location.search);
		const put = (k: string, v: string, dflt = '') =>
			v && v !== dflt ? p.set(k, v) : p.delete(k);
		put('scope', scope, 'mine');
		put('view', view, 'board');
		put('module', module);
		put('readiness', readiness);
		put('state', state);
		router.replace(p.toString() ? `${pathname}?${p}` : pathname, { scroll: false });
	}, [scope, view, module, readiness, state, router, pathname]);

	const isAdmin =
		!!data?.me.permissions.includes('work:admin') ||
		!!data?.me.permissions.includes('audit:read_all');
	const byCol = useMemo(() => {
		const m: Record<string, WorkItem[]> = {};
		for (const c of LANES) m[c.id] = [];
		for (const it of data?.items ?? []) m[laneOf(it)]?.push(it);
		return m;
	}, [data]);
	const modules = useMemo(
		() => [...new Set((data?.items ?? []).map((i) => i.module_id).filter(Boolean))] as string[],
		[data],
	);

	const sensors = useSensors(
		useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
		useSensor(TouchSensor, { activationConstraint: { delay: 220, tolerance: 6 } }),
		useSensor(KeyboardSensor),
	);

	const cockpit = useCockpit();
	// an item opens in the Cockpit pop-up over the board; its own page stays at /work/items/:id
	const open = (id: string) => cockpit.open(id);

	const move = async (item: WorkItem, to: State, reason?: string) => {
		try {
			await workApi.transition(item.id, to, item.version, reason);
			setNotice(null);
			load();
		} catch (e) {
			setError(e);
			load();
		}
	};

	const onDragEnd = (e: DragEndEvent) => {
		const item = data?.items.find((i) => i.id === e.active.id);
		const col = LANES.find((c) => c.id === e.over?.id);
		if (!item || !col || laneOf(item) === col.id) return;
		const to = moveTarget(item, col);
		if (!to) {
			setNotice(
				item.step_instance_id
					? `"${displayTitle(item.title)}" belongs to a process step: it moves on when the step is submitted or decided (open it, or use Focus mode).`
					: `"${displayTitle(item.title)}" cannot move to ${col.label} from ${item.state_label}.`,
			);
			return;
		}
		if (to === 'BLOCKED' || to === 'WAITING_INPUT' || to === 'CANCELED')
			setPending({ item, to });
		else void move(item, to);
	};

	return (
		<div className={styles.page}>
			<div className={styles.inner}>
				<PageHeader
					title="Work"
					sub="Approvals, decisions and tasks for you and your roles, from every module. Decide an approval on its card, with your reason; agents only prepare the evidence."
					actions={
						<>
							<button
								type="button"
								className={styles.ghost}
								onClick={() => setCreating(true)}
							>
								New item
							</button>
							<button
								type="button"
								className={styles.cockpitBtn}
								title="Go through your open items one at a time, each with its evidence and the agent beside it"
								onClick={() => cockpit.open()}
							>
								Focus mode
							</button>
						</>
					}
				/>
				<div className={styles.toolbar}>
					<div className={styles.seg} role="radiogroup" aria-label="Whose work">
						{[
							...SCOPES,
							...(isAdmin ? [['all', 'Everyone'] as [string, string]] : []),
						].map(([id, label]) => (
							<button
								key={id}
								type="button"
								role="radio"
								aria-checked={scope === id}
								className={scope === id ? styles.segOn : styles.segBtn}
								onClick={() => setScope(id)}
							>
								{label}
							</button>
						))}
					</div>
					<select
						aria-label="Module"
						className={styles.pillSelect}
						value={module}
						onChange={(e) => setModule(e.target.value)}
					>
						<option value="">All modules</option>
						{[...new Set([...modules, module].filter(Boolean))].map((m) => (
							<option key={m} value={m}>
								{moduleName(m)}
							</option>
						))}
					</select>
					<select
						aria-label="Agent preparation"
						className={styles.pillSelect}
						value={readiness}
						onChange={(e) => setReadiness(e.target.value)}
					>
						<option value="">Any preparation</option>
						<option value="prepared">Prepared by an agent</option>
						<option value="preparing">Agent preparing</option>
						<option value="needs_evidence">Agent needs evidence</option>
						<option value="failed">Preparation failed</option>
					</select>
					<select
						aria-label="State"
						className={styles.pillSelect}
						value={state}
						onChange={(e) => setState(e.target.value)}
					>
						<option value="">Any state</option>
						<option value="AWAITING_APPROVAL">Awaiting approval</option>
						<option value="BLOCKED">Blocked</option>
						<option value="WAITING_INPUT">Waiting for input</option>
						<option value="IN_PROGRESS">In progress</option>
						<option value="READY">Ready</option>
					</select>
					<input
						className={styles.input}
						type="search"
						placeholder="Search titles"
						aria-label="Search titles"
						value={q}
						onChange={(e) => setQ(e.target.value)}
					/>
					<div className={styles.seg} role="radiogroup" aria-label="View">
						{(['board', 'list'] as View[]).map((v) => (
							<button
								key={v}
								type="button"
								role="radio"
								aria-checked={view === v}
								className={view === v ? styles.segOn : styles.segBtn}
								onClick={() => setView(v)}
							>
								{v === 'board' ? 'Board' : 'List'}
							</button>
						))}
					</div>
				</div>
				{notice && (
					<p className={styles.warn} role="status">
						{notice}
					</p>
				)}
				<ErrorBox error={error} />
				{!data && !error && <p className={styles.muted}>Loading your work…</p>}
				{data && view === 'board' && (
					<DndContext sensors={sensors} onDragEnd={onDragEnd}>
						<div className={`${styles.board} ${styles.board4}`}>
							{LANES.map((c) => (
								<ColumnView
									key={c.id}
									col={c}
									items={byCol[c.id] ?? []}
									onOpen={open}
									onChanged={load}
								/>
							))}
						</div>
					</DndContext>
				)}
				{data && view === 'list' && (
					<div className={styles.listView}>
						{LANES.map((c) =>
							byCol[c.id]?.length ? (
								<section key={c.id} className={styles.stack} aria-label={c.label}>
									<h2 className={styles.h2}>
										{c.label} · {byCol[c.id]!.length}
									</h2>
									<ul className={styles.list}>
										{byCol[c.id]!.map((it) => (
											<li key={it.id}>
												<button
													type="button"
													className={styles.listRow}
													style={{
														width: '100%',
														textAlign: 'start',
														font: 'inherit',
														cursor: 'pointer',
													}}
													onClick={() => open(it.id)}
												>
													<span className={styles.listMain}>
														<span
															className={styles.listTitle}
															data-no-translate
														>
															{displayTitle(it.title)}
														</span>
														<span className={styles.row}>
															<StateBadge item={it} />
															<ReadinessBadge
																readiness={it.readiness}
															/>
															<PriorityText item={it} />
															<span className={styles.small}>
																{typeAndModule(it)}
																{it.due_at
																	? ` · due ${day(it.due_at)}`
																	: ''}
															</span>
														</span>
													</span>
													{it.human_owner_id && (
														<Avatar
															person={it.owner}
															id={it.human_owner_id}
														/>
													)}
												</button>
											</li>
										))}
									</ul>
								</section>
							) : null,
						)}
						{!data.items.length && (
							<p className={styles.empty}>No work in this view.</p>
						)}
					</div>
				)}
			</div>
			<CockpitHost onChanged={load} />
			{creating && data && (
				<NewItemDialog
					people={data.people}
					canAssign={data.me.permissions.includes('work:assign')}
					onClose={() => setCreating(false)}
					onCreated={(it) => {
						setCreating(false);
						load();
						open(it.id);
					}}
				/>
			)}
			{pending && (
				<ReasonDialog
					title={
						pending.to === 'CANCELED'
							? 'Cancel this item'
							: pending.to === 'BLOCKED'
								? 'What blocks it?'
								: 'What does it wait for?'
					}
					label="Reason"
					min={pending.to === 'CANCELED' ? 5 : 3}
					confirm="Move"
					onCancel={() => setPending(null)}
					onConfirm={(r) => {
						const p = pending;
						setPending(null);
						void move(p.item, p.to, r);
					}}
				/>
			)}
		</div>
	);
}
