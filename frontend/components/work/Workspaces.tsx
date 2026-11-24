'use client';

/* The fourth column's workspaces (owner, 18 Nov 2026: "move your projects above tasks, call the column Workspaces and
   Tasks"): one separate block per project or loose process, each a coloured bar of its stages — green done, yellow
   the current step, red blocked, grey still to come — with a round mark after a stage that ends in a gate (G1, G2),
   the status on the right and the current step with who does it under the bar. The pointer on a block opens its brief
   (a short description, its cycle and its deadline); a blocked block's bar is red (owner, 20 Nov 2026). The legend appears while the pointer
   is in the section, floating over the column head, so nothing moves. Read from the process's own step rows. */

import Link from 'next/link';
import type { HomeOverview, Stage } from './types';
import s from './workspaces.module.css';

type Run = {
	id: string;
	title: string;
	href: string;
	stages: Stage[];
	health: string;
	/** what the hover shows (owner, 20 Nov 2026): a brief description, the cycle, the deadline */
	about: string;
	cycle: string;
	deadline: string | null;
};

const shortDay = (iso: string) =>
	new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });

/** A description without the internal references a builder added in brackets ("(W8 and fpa_store.budget_change_
    request)", "(W3, W4)"): the reader gets the sentence. */
const brief = (text: string) =>
	text.replace(/\s*\((?:[^()]*\b(?:W\d+|[a-z_]+\.[a-z_]+)\b[^()]*)\)/g, '').trim();

/** The project's own end date, else the next date one of its stages is due (said so). */
function deadline(end: string | null | undefined, stages: Stage[]): string | null {
	if (end) return `Deadline ${shortDay(end)}`;
	const next = stages
		.filter((x) => x.state !== 'done' && x.due_at)
		.sort((a, b) => a.due_at!.localeCompare(b.due_at!))[0];
	return next ? `Next deadline ${shortDay(next.due_at!)} · ${next.title}` : null;
}

const STATUS: Record<string, { word: string; cls: string }> = {
	blocked: { word: 'Blocked', cls: s.stBlocked },
	active: { word: 'In progress', cls: s.stActive },
	completed: { word: 'Done', cls: s.stDone },
	waiting: { word: 'Waiting', cls: s.stWaiting },
};

function status(r: Run) {
	if (r.health === 'blocked' || r.stages.some((x) => x.state === 'blocked'))
		return STATUS.blocked!;
	if (r.health === 'completed' || (r.stages.length && r.stages.every((x) => x.state === 'done')))
		return STATUS.completed!;
	if (r.stages.some((x) => x.state === 'current' || x.state === 'done')) return STATUS.active!;
	return STATUS.waiting!;
}

function Bar({ stages }: { stages: Stage[] }) {
	return (
		<span className={s.bar} aria-hidden>
			{stages.map((x) => (
				<span key={x.key} className={s.step}>
					<span className={`${s.seg} ${s[`seg_${x.state}`]}`} title={x.title} />
					{x.gate ? (
						<span
							className={`${s.gate} ${x.state === 'blocked' ? s.gateBlocked : ''}`}
							title={`${x.gate.id}${x.gate.name ? ` · ${x.gate.name}` : ''}`}
						>
							{x.gate.id}
						</span>
					) : null}
				</span>
			))}
		</span>
	);
}

function Block({ r }: { r: Run }) {
	const st = status(r);
	const blocked = st === STATUS.blocked;
	const at = r.stages.findIndex((x) => x.state === 'current' || x.state === 'blocked');
	const cur = at >= 0 ? r.stages[at]! : null;
	const line = cur
		? `${cur.title}${cur.who ? ` · ${cur.who}` : ''}${cur.state === 'blocked' && cur.reason ? ` · ${cur.reason}` : ''}`
		: r.stages.length && r.stages.every((x) => x.state === 'done')
			? 'All stages done'
			: `Not started · ${r.stages.length} stages`;
	return (
		<Link
			href={r.href}
			className={`${s.block} ${blocked ? s.blockBlocked : ''}`}
			aria-label={`${r.title}: ${st.word}${cur ? `, step ${at + 1} of ${r.stages.length}, ${line}` : ''}`}
		>
			<span className={s.head}>
				<b data-no-translate>{r.title}</b>
				<span className={`${s.status} ${st.cls}`}>{st.word}</span>
			</span>
			{r.stages.length ? <Bar stages={r.stages} /> : null}
			<span className={cur?.state === 'blocked' ? s.lineBlocked : s.line} data-no-translate>
				{line}
			</span>
			{/* the pointer on the block opens its brief: what it is, its cycle and its deadline */}
			<span className={s.reveal}>
				<span>
					<span className={s.about}>
						{r.about ? <span data-no-translate>{r.about}</span> : null}
						<span className={s.facts}>
							{r.cycle ? (
								<span>
									<i>Cycle</i> <b data-no-translate>{r.cycle}</b>
								</span>
							) : null}
							<span>
								<i>Deadline</i> <b>{r.deadline ?? 'none set'}</b>
							</span>
						</span>
					</span>
				</span>
			</span>
		</Link>
	);
}

/** The person's projects, then their processes that no project of theirs covers, each as its own block. */
export function WorkspaceBlocks({
	h,
	startHref,
	startN,
}: {
	h: HomeOverview;
	startHref: string;
	startN: number;
}) {
	// a process shows as its own block unless its project is one of the person's projects (then the project does)
	const own = new Set((h.projects ?? []).map((p) => p.id));
	const runs: Run[] = [
		...(h.projects ?? []).map((p) => ({
			id: p.id,
			title: p.name,
			href: `/projects/${p.id}`,
			stages: p.stages,
			health: p.health,
			about: brief(p.description ?? ''),
			cycle: p.lead_process?.template ?? '',
			deadline: deadline(p.planned_end_at, p.stages),
		})),
		...(h.processes ?? [])
			.filter((p) => !p.project_id || !own.has(p.project_id))
			.map((p) => ({
				id: p.id,
				title: p.title,
				href: `/processes/${p.id}`,
				stages: p.stages,
				health: p.health,
				about: '',
				cycle: p.template_title,
				deadline: deadline(null, p.stages),
			})),
	];
	return (
		<section className={s.section} aria-label="Workspaces">
			<Link href={startHref} className={s.start} scroll={false}>
				<span>
					<b>Start a workflow</b>
					<span>
						{startN === 0
							? 'None published for you yet'
							: `${startN} ${startN === 1 ? 'workflow' : 'workflows'} you may start`}
					</span>
				</span>
				<span className={s.plus} aria-hidden>
					+
				</span>
			</Link>
			{runs.length ? (
				<ul className={s.legend} aria-label="What the colours mean">
					<li>
						<i className={s.seg_done} /> Done
					</li>
					<li>
						<i className={s.seg_current} /> In progress
					</li>
					<li>
						<i className={s.seg_blocked} /> Blocked
					</li>
					<li>
						<i className={s.seg_todo} /> Not started
					</li>
					<li>
						<em className={s.gate}>G</em> Gate
					</li>
				</ul>
			) : null}
			{runs.map((r) => (
				<Block key={r.id} r={r} />
			))}
		</section>
	);
}
