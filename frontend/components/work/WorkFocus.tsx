'use client';

/* One work item in focus (spec §3.3): what it is, the evidence strip, the agent's preparation, the options with their
   pros and cons, and the explicit confirmation. Choosing an option only selects it: the decision happens when the
   person writes a rationale and presses "Confirm decision", and the API then checks authority, segregation of
   duties, the item's version, the freshness of the evidence and every gate before anything changes. When the evidence
   does not support a recommendation, the card says so and offers to prepare again, request evidence or escalate. */

import { ExportFileCard, isExportFileRef } from './ExportFileCard';
import Link from 'next/link';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { BaselineTaskCard } from '@/components/baseline/BaselinePanel';
import { TargetApprovalCard } from '@/components/targets/TargetPanel';
import { BudgetTaskCard } from '@/components/budget/BudgetPanel';
import { ContextPanel, type Tab } from './ContextPanel';
import { WorkError, idempotencyKey, workApi } from './api';
import { StepForm } from './StepForm';
import type { Context, Option, PackageView, Person, StepView, WorkItem } from './types';
import {
	Avatar,
	ErrorBox,
	ReadinessBadge,
	ReasonDialog,
	StateBadge,
	VerifyBadge,
	day,
	when,
	MODULE_LABEL,
	TYPE_LABEL,
} from './ui';
import styles from './work.module.css';

const LETTER = 'ABCDEFGH';

function Strip({ ctx, pv }: { ctx: Context | null; pv: PackageView | null }) {
	const s = ctx?.evidence_summary;
	if (!s) return null;
	const verified = s.claims.VERIFIED ?? 0;
	const unsupported = (s.claims.UNSUPPORTED ?? 0) + (s.claims.MISSING ?? 0);
	const stale = pv?.fresh && !pv.fresh.fresh;
	return (
		<div className={styles.strip} aria-label="Context and evidence status">
			<span className={styles.badge}>
				{s.sources} source{s.sources === 1 ? '' : 's'}
			</span>
			<span className={verified ? styles.badgeOk : styles.badge}>
				{verified} verified claim{verified === 1 ? '' : 's'}
			</span>
			{unsupported > 0 && <span className={styles.badgeBad}>{unsupported} unsupported</span>}
			<span className={styles.badge}>
				{s.documents} document{s.documents === 1 ? '' : 's'}
			</span>
			{s.documents_outdated > 0 && (
				<span className={styles.badgeWarn}>{s.documents_outdated} outdated</span>
			)}
			{s.documents_restricted > 0 && (
				<span className={styles.badge}>{s.documents_restricted} restricted</span>
			)}
			{pv?.package &&
				(stale ? (
					<span className={styles.badgeWarn}>Sources changed: prepare again</span>
				) : (
					<span className={styles.badgeOk}>Sources current</span>
				))}
			{pv?.package && (
				<span className={styles.small}>Prepared {when(pv.package.created_at)}</span>
			)}
		</div>
	);
}

function OptionCard({
	o,
	i,
	chosen,
	onChoose,
	recommended,
}: {
	o: Option;
	i: number;
	chosen: boolean;
	onChoose: () => void;
	recommended: boolean;
}) {
	const executable = o.route_key && o.status !== 'DRAFT';
	return (
		<button
			type="button"
			className={styles.option}
			aria-pressed={chosen}
			onClick={onChoose}
			disabled={!executable}
		>
			<span className={styles.spread}>
				<span className={styles.optionKey}>OPTION {LETTER[i] ?? i + 1}</span>
				<span className={styles.row}>
					{recommended && <span className={styles.badgeAccent}>Recommended</span>}
					{o.origin === 'template' && <span className={styles.badge}>Process route</span>}
					{o.origin === 'alternative' && (
						<span className={styles.badgeInfo}>
							Your alternative{o.status === 'DRAFT' ? ' · draft' : ''}
						</span>
					)}
				</span>
			</span>
			<b data-no-translate>{o.title}</b>
			{o.recommendation && (
				<span className={styles.small} data-no-translate>
					{o.recommendation}
				</span>
			)}
			{(o.pros.length > 0 || o.cons.length > 0) && (
				<span className={styles.pc}>
					<span>
						<b>For</b>
						<ul>
							{o.pros.map((p) => (
								<li key={p} data-no-translate>
									{p}
								</li>
							))}
						</ul>
					</span>
					<span>
						<b>Against</b>
						<ul>
							{o.cons.map((p) => (
								<li key={p} data-no-translate>
									{p}
								</li>
							))}
						</ul>
					</span>
				</span>
			)}
			{o.impact && (
				<span className={styles.small} data-no-translate>
					Impact: {o.impact}
				</span>
			)}
			{o.required_checks.length > 0 && (
				<span className={styles.small}>Still to check: {o.required_checks.join('; ')}</span>
			)}
			{o.next_step && <span className={styles.small}>Then: {o.next_step}</span>}
			{o.status_reason && (
				<span
					className={o.status === 'UNSUPPORTED_FIGURES' ? styles.blocked : styles.small}
				>
					{o.status_reason}
				</span>
			)}
		</button>
	);
}

export function WorkFocus({
	itemId,
	aiOpen,
	onToggleAi,
	onDecided,
	tab,
	onTab,
	highlight,
	refreshKey = 0,
	compact = false,
	onLoaded,
	onNext,
	onClose,
}: {
	itemId: string;
	aiOpen: boolean;
	onToggleAi: () => void;
	onDecided?: () => void;
	tab: Tab;
	onTab: (t: Tab) => void;
	highlight?: string | null;
	refreshKey?: number;
	/** inside the Cockpit pop-up: its header names the step and the process, so the card does not repeat them */
	compact?: boolean;
	onLoaded?: (item: WorkItem, step: StepView | null) => void;
	onNext?: () => void;
	onClose?: () => void;
}) {
	const [item, setItem] = useState<WorkItem | null>(null);
	const [step, setStep] = useState<StepView | null>(null);
	const [pv, setPv] = useState<PackageView | null>(null);
	const [ctx, setCtx] = useState<Context | null>(null);
	const [error, setError] = useState<unknown>(null);
	const [actionError, setActionError] = useState<unknown>(null);
	const [chosen, setChosen] = useState<string | null>(null);
	const [rationale, setRationale] = useState('');
	const [busy, setBusy] = useState(false);
	const [n, setN] = useState(0);
	const [dialog, setDialog] = useState<string | null>(null);
	const [people, setPeople] = useState<Person[]>([]);
	const [done, setDone] = useState<string | null>(null);
	const [recorded, setRecorded] = useState<{ id: string; next: string; at: string } | null>(null);
	const [allFacts, setAllFacts] = useState(false);
	const key = useRef<string>(idempotencyKey());
	const loaded = useRef(onLoaded);
	loaded.current = onLoaded;

	const load = useCallback(() => {
		Promise.all([workApi.item(itemId), workApi.package(itemId), workApi.context(itemId)])
			.then(([a, b, c]) => {
				setItem(a.item);
				setStep(a.step);
				setPv(b);
				setCtx(c);
				setError(null);
				loaded.current?.(a.item, a.step);
			})
			.catch(setError);
	}, [itemId]);

	useEffect(() => {
		setItem(null);
		setPv(null);
		setCtx(null);
		setChosen(null);
		setRationale('');
		setDone(null);
		setRecorded(null);
		setAllFacts(false);
		setActionError(null);
		key.current = idempotencyKey();
	}, [itemId]);
	useEffect(load, [load, n, refreshKey]);
	// while the agent prepares, read again now and then
	useEffect(() => {
		if (!item || !['queued', 'preparing'].includes(item.readiness)) return;
		const t = setTimeout(() => setN((x) => x + 1), 4000);
		return () => clearTimeout(t);
	}, [item]);

	const options = useMemo(() => pv?.options ?? [], [pv]);
	const chosenOption = options.find((o) => o.id === chosen) ?? null;
	const canDecide = !!item?.allowed_actions.includes('decide');
	const pkg = pv?.package ?? null;
	const cannotRecommend = !pkg || pkg.status === 'INSUFFICIENT_EVIDENCE';
	const act = async (fn: () => Promise<unknown>) => {
		setBusy(true);
		setActionError(null);
		try {
			await fn();
			setN((x) => x + 1);
		} catch (e) {
			setActionError(e);
		} finally {
			setBusy(false);
		}
	};
	const loadPeople = () =>
		workApi
			.list({ scope: 'mine' })
			.then((d) => setPeople(d.people))
			.catch(() => undefined);

	const confirm = async () => {
		if (!item || !chosenOption) return;
		setBusy(true);
		setActionError(null);
		try {
			const r = await workApi.decide(item.id, {
				option_id: chosenOption.id,
				decision_package_id: pkg?.id,
				rationale,
				expected_work_item_version: item.version,
				idempotency_key: key.current,
			});
			setRecorded({
				id: r.decision.id,
				next: r.next_step.replace(/_/g, ' '),
				at: new Date().toISOString(),
			});
			onDecided?.();
		} catch (e) {
			setActionError(e);
			if (e instanceof WorkError && e.status === 409) setN((x) => x + 1);
		} finally {
			setBusy(false);
		}
	};

	if (error) return <ErrorBox error={error} />;
	if (!item) return <p className={styles.muted}>Opening the item…</p>;
	const legacy = !!item.legacy;
	const stale = !!pv?.fresh && !pv.fresh.fresh;

	return (
		<div className={styles.taskCard}>
			{!compact && (
				<>
					<div className={styles.crumb}>
						<span>{TYPE_LABEL[item.type] ?? item.type}</span>
						{item.module_id && (
							<span>· {MODULE_LABEL[item.module_id] ?? item.module_id}</span>
						)}
						{step && (
							<>
								<span>·</span>
								<Link href={`/processes/${step.process.id}`} data-no-translate>
									{step.process.title}
								</Link>
								<span>› {step.title ?? step.key}</span>
							</>
						)}
					</div>
					<h1 className={styles.taskTitle} data-no-translate>
						{item.title}
					</h1>
				</>
			)}
			<div className={styles.row}>
				<StateBadge item={item} />
				<ReadinessBadge readiness={item.readiness} />
				{item.human_owner_id ? (
					<span className={styles.row}>
						<Avatar person={item.owner} id={item.human_owner_id} />
						<span className={styles.small} data-no-translate>
							{item.owner?.name ?? item.human_owner_id}
						</span>
					</span>
				) : item.assignee_role ? (
					<span className={styles.badge}>
						In the queue of {item.assignee_role.replace(/_/g, ' ')}
					</span>
				) : null}
				{item.due_at && <span className={styles.small}>Due {day(item.due_at)}</span>}
				{item.rank_reasons.length > 0 && (
					<span className={styles.small}>· {item.rank_reasons.join(' · ')}</span>
				)}
			</div>
			{item.description && (
				<p className={styles.muted} data-no-translate style={{ whiteSpace: 'pre-wrap' }}>
					{item.description}
				</p>
			)}
			{isExportFileRef(item.impact?.export_file) && (
				<ExportFileCard file={item.impact.export_file} />
			)}
			{typeof item.impact?.financial_baseline === 'string' && (
				<BaselineTaskCard baselineId={item.impact.financial_baseline} />
			)}
			{item.type === 'approval' &&
				item.module_id === 'budgeting_fpa' &&
				item.impact?.gate === 'G1' && (
					<TargetApprovalCard itemId={item.id} onDecided={onDecided} />
				)}
			{item.module_id === 'budgeting_fpa' &&
				(typeof item.impact?.budget_cycle === 'string' ||
					item.impact?.gate === 'G2' ||
					item.impact?.gate === 'G3' ||
					item.type === 'form') && (
					<BudgetTaskCard itemId={item.id} onDecided={onDecided} />
				)}
			{item.state === 'BLOCKED' && item.blocked_reason && (
				<p className={styles.error}>Blocked: {item.blocked_reason}</p>
			)}
			{legacy && (
				<p className={styles.note}>
					{item.legacy!.note}{' '}
					<Link href={item.legacy!.open} className={styles.link}>
						Open it there
					</Link>
				</p>
			)}
			{!legacy && <Strip ctx={ctx} pv={pv} />}
			{done && (
				<p className={styles.note} role="status">
					{done}
				</p>
			)}
			{recorded && (
				<div className={styles.confirmed} role="status">
					<b>Decision recorded</b>
					<span className={styles.small}>
						Recorded by the server at {when(recorded.at)} as {recorded.id}, with the
						evidence it relied on frozen. The process moves on to: {recorded.next}.
					</span>
					{(onNext || onClose) && (
						<div className={styles.row}>
							{onNext && (
								<button type="button" className={styles.primary} onClick={onNext}>
									Next item
								</button>
							)}
							{onClose && (
								<button type="button" className={styles.ghost} onClick={onClose}>
									Close
								</button>
							)}
						</div>
					)}
				</div>
			)}

			{/* the agent's preparation */}
			{!legacy && (item.type === 'decision' || item.type === 'approval' || pkg) && (
				<section className={styles.section} aria-label="AI preparation">
					<div className={styles.spread}>
						<p className={styles.h2}>AI preparation</p>
						<span className={styles.row}>
							{pkg && <VerifyBadge state={stale ? 'STALE' : pkg.status} />}
							{item.allowed_actions.includes('prepare') && (
								<button
									type="button"
									className={styles.link}
									disabled={busy}
									onClick={() =>
										void act(() =>
											workApi
												.prepare(item.id)
												.then((r) =>
													setDone(
														r.unchanged
															? (r.message ?? 'Nothing changed.')
															: 'The agent is preparing it again.',
													),
												),
										)
									}
								>
									{pkg ? 'Prepare again' : 'Ask the agent to prepare'}
								</button>
							)}
						</span>
					</div>
					{['queued', 'preparing'].includes(item.readiness) && (
						<p className={styles.muted}>
							The agent is preparing this item. You can read the context meanwhile.
						</p>
					)}
					{pkg ? (
						<>
							<p className={styles.h3} data-no-translate>
								{pkg.summary}
							</p>
							{pv!.claims.length > 0 && (
								<ul className={styles.facts}>
									{(allFacts ? pv!.claims : pv!.claims.slice(0, 5)).map((c) => (
										<li key={c.id} className={styles.fact}>
											<VerifyBadge state={c.verification_state} />
											<span data-no-translate>{c.statement}</span>
										</li>
									))}
								</ul>
							)}
							{pv!.claims.length > 5 && (
								<button
									type="button"
									className={styles.link}
									style={{ alignSelf: 'flex-start' }}
									onClick={() => setAllFacts((x) => !x)}
								>
									{allFacts
										? 'Show fewer facts'
										: `Show all ${pv!.claims.length} facts`}
								</button>
							)}
							{pkg.unknowns.length > 0 && (
								<div className={styles.gaps}>
									<span className={styles.gapsLabel}>Gaps</span>
									<ul>
										{pkg.unknowns.map((u) => (
											<li key={u}>{u.trim().replace(/[.;]+$/, '')}</li>
										))}
									</ul>
								</div>
							)}
							<p className={styles.small}>
								Every figure is checked against the evidence it cites. A fact marked
								unsupported is not in its sources: treat it as unverified.{' '}
								<button
									type="button"
									className={styles.link}
									onClick={() => onTab('evidence')}
								>
									See the evidence
								</button>
							</p>
						</>
					) : (
						!['queued', 'preparing'].includes(item.readiness) && (
							<p className={styles.muted}>Not prepared yet.</p>
						)
					)}
				</section>
			)}

			{/* the decision */}
			{!legacy &&
				(item.type === 'decision' || item.type === 'approval') &&
				item.state === 'AWAITING_APPROVAL' &&
				!recorded && (
					<section className={styles.stack} aria-label="Decision">
						{cannotRecommend && (
							<p className={styles.warn}>
								Cannot recommend yet:{' '}
								{pkg
									? 'the evidence does not support a recommendation.'
									: 'the item has not been prepared.'}{' '}
								You can still choose a route of the process once its gates pass,
								request evidence, or escalate.
							</p>
						)}
						{stale && (
							<p className={styles.warn}>
								A source changed since the package was prepared: prepare again
								before deciding.
							</p>
						)}
						<div className={styles.options}>
							{options.map((o, i) => (
								<OptionCard
									key={o.id}
									o={o}
									i={i}
									chosen={chosen === o.id}
									recommended={
										pkg?.recommendation === o.route_key && o.origin === 'agent'
									}
									onChoose={() => setChosen(chosen === o.id ? null : o.id)}
								/>
							))}
							<button
								type="button"
								className={`${styles.option} ${styles.discuss}`}
								aria-pressed={aiOpen}
								onClick={onToggleAi}
							>
								{aiOpen ? 'Close the discussion' : 'Discuss with AI'}
								<span className={styles.small}>
									Ask about the evidence, challenge a fact, or ask for another
									option
								</span>
							</button>
						</div>
						<div className={styles.row}>
							<button
								type="button"
								className={styles.ghost}
								onClick={() => {
									void loadPeople();
									setDialog('evidence');
								}}
							>
								Request evidence
							</button>
							<button
								type="button"
								className={styles.ghost}
								onClick={() => {
									void loadPeople();
									setDialog('escalate');
								}}
							>
								Escalate
							</button>
							{item.allowed_actions.includes('prepare') && pkg && (
								<button
									type="button"
									className={styles.ghost}
									onClick={() => setDialog('alternative')}
								>
									Suggest another option
								</button>
							)}
						</div>
						{chosenOption && (
							<div className={styles.confirm}>
								<p className={styles.h3}>
									You selected:{' '}
									<span data-no-translate>{chosenOption.title}</span>
									{chosenOption.next_step
										? ` → then ${chosenOption.next_step}`
										: ''}
								</p>
								<p className={styles.small}>
									Selecting changes nothing. The decision is recorded only when
									you confirm it.
								</p>
								{step && step.gates.length > 0 && (
									<ul className={styles.checks} aria-label="Checks">
										{step.gates.map((g) => (
											<li key={g.name + (g.policy ?? '')} data-ok={g.ok}>
												<span
													className={styles.checkIcon}
													aria-label={g.ok ? 'passes' : 'fails'}
												>
													{g.ok ? '✓' : '!'}
												</span>{' '}
												{g.label}
												<span className={styles.small}> · {g.detail}</span>
												{g.policy ? (
													<span className={styles.small}>
														{' '}
														(organisation policy)
													</span>
												) : null}
											</li>
										))}
									</ul>
								)}
								{step && step.exclude.length > 0 && (
									<p className={styles.small}>
										Segregation of duties: not for{' '}
										{step.exclude.join(', ').replace(/_/g, ' ')}.
									</p>
								)}
								<label className={styles.label}>
									Rationale (required)
									<textarea
										className={styles.textarea}
										value={rationale}
										onChange={(e) => setRationale(e.target.value)}
										placeholder="Why this route, on which evidence"
									/>
								</label>
								{!canDecide && (
									<p className={styles.warn}>
										You may read this decision but not confirm it: it needs its
										owner, holding a role with decision authority.
									</p>
								)}
								<div className={styles.row}>
									<button
										type="button"
										className={styles.primary}
										disabled={
											busy || !canDecide || rationale.trim().length < 10
										}
										onClick={() => void confirm()}
									>
										Confirm decision
									</button>
									<button
										type="button"
										className={styles.ghost}
										onClick={() => setChosen(null)}
									>
										Clear the selection
									</button>
								</div>
							</div>
						)}
					</section>
				)}

			{/* a form or review step */}
			{!legacy && step && step.form && item.allowed_actions.includes('submit') && (
				<section className={styles.section} aria-label="Step form">
					<p className={styles.h2}>{step.title ?? 'Form'}</p>
					<StepForm
						schema={step.form}
						busy={busy}
						submitLabel="Submit"
						onSubmit={(data) =>
							void act(() =>
								workApi
									.submitStep(step.process.id, step.step_id, data, item.version)
									.then(() => onDecided?.()),
							)
						}
					/>
				</section>
			)}
			{!legacy && step && !step.form && item.allowed_actions.includes('submit') && (
				<button
					type="button"
					className={styles.primary}
					disabled={busy}
					onClick={() =>
						void act(() =>
							workApi.submitStep(step.process.id, step.step_id, {}, item.version),
						)
					}
				>
					Mark this step done
				</button>
			)}

			{/* working actions */}
			{!legacy && (
				<div className={styles.row} aria-label="Actions">
					{item.allowed_actions.includes('claim') && (
						<button
							type="button"
							className={styles.primary}
							disabled={busy}
							onClick={() => void act(() => workApi.claim(item.id, item.version))}
						>
							Claim it
						</button>
					)}
					{item.allowed_actions
						.filter((a) => a.startsWith('move:'))
						.map((a) => {
							const to = a.slice(5);
							const label: Record<string, string> = {
								READY: 'Hand to the agent',
								IN_PROGRESS: 'Start',
								WAITING_INPUT: 'Waiting for input',
								BLOCKED: 'Blocked',
								IN_REVIEW: 'Send for review',
								COMPLETED: 'Done',
								DRAFT: 'Back to draft',
								CANCELED: 'Cancel',
							};
							return (
								<button
									key={a}
									type="button"
									className={to === 'CANCELED' ? styles.danger : styles.ghost}
									disabled={busy}
									onClick={() =>
										to === 'CANCELED' ||
										to === 'BLOCKED' ||
										to === 'WAITING_INPUT'
											? setDialog(to === 'CANCELED' ? 'cancel' : `move:${to}`)
											: void act(() =>
													workApi.transition(item.id, to, item.version),
												)
									}
								>
									{label[to] ?? to}
								</button>
							);
						})}
					{item.allowed_actions.includes('assign') && (
						<button
							type="button"
							className={styles.ghost}
							onClick={() => {
								void loadPeople();
								setDialog('assign');
							}}
						>
							Reassign
						</button>
					)}
					{item.allowed_actions.includes('snooze') && (
						<button
							type="button"
							className={styles.ghost}
							onClick={() => setDialog('snooze')}
						>
							Snooze
						</button>
					)}
				</div>
			)}
			<ErrorBox error={actionError} />
			{actionError instanceof WorkError &&
				actionError.code === 'stale_evidence' &&
				item.allowed_actions.includes('prepare') && (
					<button
						type="button"
						className={styles.primary}
						onClick={() => void act(() => workApi.prepare(item.id))}
					>
						Prepare again now
					</button>
				)}

			<ContextPanel
				itemId={item.id}
				tab={tab}
				onTab={onTab}
				highlight={highlight}
				legacy={legacy}
				refreshKey={n + refreshKey}
			/>

			{dialog === 'cancel' && (
				<ReasonDialog
					title="Cancel this item"
					label="Why"
					confirm="Cancel the item"
					onCancel={() => setDialog(null)}
					onConfirm={(r) => {
						setDialog(null);
						void act(() => workApi.transition(item.id, 'CANCELED', item.version, r));
					}}
				/>
			)}
			{dialog?.startsWith('move:') && (
				<ReasonDialog
					title={dialog === 'move:BLOCKED' ? 'What blocks it?' : 'What does it wait for?'}
					label="Reason"
					min={3}
					confirm="Move"
					onCancel={() => setDialog(null)}
					onConfirm={(r) => {
						const to = dialog.slice(5);
						setDialog(null);
						void act(() => workApi.transition(item.id, to, item.version, r));
					}}
				/>
			)}
			{dialog === 'alternative' && (
				<ReasonDialog
					title="Suggest another option"
					label="What alternative do you want the agent to draft?"
					confirm="Draft it"
					onCancel={() => setDialog(null)}
					onConfirm={(r) => {
						setDialog(null);
						void act(() => workApi.alternative(item.id, r));
					}}
				/>
			)}
			{(dialog === 'evidence' || dialog === 'escalate' || dialog === 'assign') && (
				<PersonReason
					title={
						dialog === 'evidence'
							? 'Request evidence'
							: dialog === 'escalate'
								? 'Escalate'
								: 'Reassign'
					}
					label={dialog === 'evidence' ? 'What is missing' : 'Reason'}
					people={people}
					optionalPerson={dialog === 'evidence'}
					min={dialog === 'escalate' ? 10 : 5}
					onCancel={() => setDialog(null)}
					onConfirm={(person, reason) => {
						const d = dialog;
						setDialog(null);
						void act(() =>
							d === 'evidence'
								? workApi.requestEvidence(item.id, reason, person || undefined)
								: d === 'escalate'
									? workApi.escalate(item.id, person, reason)
									: workApi.assign(item.id, person, reason, item.version),
						);
					}}
				/>
			)}
			{dialog === 'snooze' && (
				<SnoozeDialog
					onCancel={() => setDialog(null)}
					onConfirm={(until, reason) => {
						setDialog(null);
						void act(() => workApi.snooze(item.id, until, reason, item.version));
					}}
				/>
			)}
		</div>
	);
}

function PersonReason({
	title,
	label,
	people,
	optionalPerson,
	min,
	onCancel,
	onConfirm,
}: {
	title: string;
	label: string;
	people: Person[];
	optionalPerson?: boolean;
	min: number;
	onCancel: () => void;
	onConfirm: (person: string, reason: string) => void;
}) {
	const [p, setP] = useState('');
	const [r, setR] = useState('');
	return (
		<div
			className={styles.scrim}
			role="presentation"
			onMouseDown={(e) => e.target === e.currentTarget && onCancel()}
		>
			<div className={styles.dialog} role="dialog" aria-modal="true" aria-label={title}>
				<h2 className={styles.h3}>{title}</h2>
				<label className={styles.label}>
					{optionalPerson ? 'Ask (optional)' : 'Who'}
					<select
						className={styles.select}
						value={p}
						onChange={(e) => setP(e.target.value)}
					>
						<option value="">
							{optionalPerson ? 'The item’s owner' : 'Choose a colleague'}
						</option>
						{people.map((x) => (
							<option key={x.id} value={x.id}>
								{x.name}
							</option>
						))}
					</select>
				</label>
				<label className={styles.label}>
					{label}
					<textarea
						className={styles.textarea}
						value={r}
						onChange={(e) => setR(e.target.value)}
					/>
				</label>
				<p className={styles.small}>At least {min} characters; kept in the audit trail.</p>
				<div className={styles.row}>
					<button
						type="button"
						className={styles.primary}
						disabled={r.trim().length < min || (!optionalPerson && !p)}
						onClick={() => onConfirm(p, r.trim())}
					>
						Send
					</button>
					<button type="button" className={styles.ghost} onClick={onCancel}>
						Cancel
					</button>
				</div>
			</div>
		</div>
	);
}

function SnoozeDialog({
	onCancel,
	onConfirm,
}: {
	onCancel: () => void;
	onConfirm: (until: string, reason: string) => void;
}) {
	const [d, setD] = useState('');
	const [r, setR] = useState('');
	return (
		<div
			className={styles.scrim}
			role="presentation"
			onMouseDown={(e) => e.target === e.currentTarget && onCancel()}
		>
			<div className={styles.dialog} role="dialog" aria-modal="true" aria-label="Snooze">
				<h2 className={styles.h3}>Snooze until</h2>
				<input
					className={styles.input}
					type="date"
					value={d}
					onChange={(e) => setD(e.target.value)}
				/>
				<label className={styles.label}>
					Reason (required when the item has a deadline)
					<textarea
						className={styles.textarea}
						value={r}
						onChange={(e) => setR(e.target.value)}
					/>
				</label>
				<div className={styles.row}>
					<button
						type="button"
						className={styles.primary}
						disabled={!d}
						onClick={() => onConfirm(new Date(`${d}T08:00:00`).toISOString(), r.trim())}
					>
						Snooze
					</button>
					<button type="button" className={styles.ghost} onClick={onCancel}>
						Cancel
					</button>
				</div>
			</div>
		</div>
	);
}
