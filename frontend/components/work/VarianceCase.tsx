'use client';
/* WS4 · one variance case (FF-V-08b): its figures and revisions, the measured drivers (the variance tree's cost
   centres), and the review — each driver marked supported or unexplained (a note for every unexplained one), the
   commentary with its sources, a question to a budget owner and their answer, and the Head of FP&A's acceptance (gate
   G1) or return. The screen shows only the steps the API says this person may take; the API checks them again. */

import { BrainState, type BrainCertified } from './BrainState';
import { useState } from 'react';
import { Dialog } from '@components/fpa/ui';
import { call } from './api';
import { ErrorBox, useLoad } from './ui';
import styles from './work.module.css';

type Reason = { driver: string; ref?: string; status: 'supported' | 'unexplained'; note?: string };
type Detail = {
	id: string;
	entity_name: string;
	line: string;
	period: string;
	actual: number | null;
	budget: number | null;
	variance: number | null;
	why_material: string | null;
	comparison_name: string | null;
	state: string;
	revision: number;
	stale: boolean;
	brain?: BrainCertified | null;
	version: number;
	revisions: { revision: number; variance: number | null; reason: string; created_at: string }[];
	drivers: { ref: string; driver: string; variance: number | null; unit: string }[];
	budget_owners: { id: string; name: string }[];
	allowed: string[];
	blockers_to_accept: string[];
	review: {
		reasons?: Reason[];
		commentary?: string;
		sources?: string[];
		commentary_by_name?: string;
		owner_request?: { owner: string; owner_name?: string; question: string };
		owner_answer?: { text: string };
		accepted_by_name?: string;
		return_reason?: string;
		returned_by_name?: string;
	};
};

const usd = (v: number | null) =>
	v === null
		? 'n/a'
		: v.toLocaleString('en', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const signed = (v: number | null) =>
	v === null ? 'n/a' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${usd(Math.abs(v))}`;
const STATE: Record<string, string> = {
	open: 'Open',
	explained: 'Commentary written',
	reviewed: 'Owner answered',
	closed: 'Accepted (G1)',
};

export function VarianceCase({ id, onClose }: { id: string; onClose: () => void }) {
	const [n, setN] = useState(0);
	const { data: d, error } = useLoad(
		() => call<Detail>(`/fpa/variance/cases/${encodeURIComponent(id)}`),
		[id, n],
	);
	const [err, setErr] = useState<unknown>(null);
	const [marks, setMarks] = useState<Record<string, Reason>>({});
	const [text, setText] = useState<string | null>(null);
	const [owner, setOwner] = useState('');
	const [question, setQuestion] = useState('');
	const [answer, setAnswer] = useState('');
	const [why, setWhy] = useState('');

	const send = (body: Record<string, unknown>) =>
		call<Detail>(`/fpa/variance/cases/${encodeURIComponent(id)}/review`, {
			method: 'POST',
			body: JSON.stringify({ expected_version: d?.version, ...body }),
		})
			.then(() => {
				setErr(null);
				setN((x) => x + 1);
			})
			.catch(setErr);

	if (error)
		return (
			<Dialog title="Variance case" onClose={onClose} side>
				<ErrorBox error={error} />
			</Dialog>
		);
	if (!d)
		return (
			<Dialog title="Variance case" onClose={onClose} side>
				<p className={styles.muted}>Reading the case…</p>
			</Dialog>
		);
	const can = (s: string) => d.allowed.includes(s);
	const saved = Object.fromEntries((d.review.reasons ?? []).map((r) => [r.driver, r]));
	const mark = (drv: string): Reason | undefined => marks[drv] ?? saved[drv];
	const draft = text ?? d.review.commentary ?? '';
	return (
		<Dialog
			title={`${d.entity_name} · ${d.line}`}
			sub={`${d.period} · against ${d.comparison_name ?? 'the budget'} · ${STATE[d.state] ?? d.state} · revision ${d.revision}`}
			onClose={onClose}
			side
		>
			<div className={styles.stack}>
				<ErrorBox error={err} />
				<p>
					Actual {usd(d.actual)} · budget {usd(d.budget)} · variance{' '}
					<b>{signed(d.variance)}</b> USD m · {d.why_material}
				</p>
				<BrainState b={d.brain} what="Variance" />
				{d.stale && (
					<p className={styles.note}>
						The commentary explains earlier figures (the source changed): write it again
						for revision {d.revision} before it can be accepted.
					</p>
				)}

				<p className={styles.h3}>Drivers · supported or unexplained</p>
				<div className={styles.tableWrap}>
					<table className={`${styles.table} ${styles.tableWide}`}>
						<thead>
							<tr>
								<th>Cost centre</th>
								<th>Variance</th>
								<th>Reason</th>
								<th>Note</th>
							</tr>
						</thead>
						<tbody>
							{d.drivers.map((x) => {
								const m = mark(x.driver);
								return (
									<tr key={x.ref} title={x.ref}>
										<td data-no-translate>{x.driver}</td>
										<td>{signed(x.variance)}</td>
										<td>
											<select
												className={styles.select}
												aria-label={`${x.driver}: reason`}
												disabled={!can('reasons')}
												value={m?.status ?? ''}
												onChange={(e) =>
													setMarks((o) => ({
														...o,
														[x.driver]: {
															driver: x.driver,
															ref: x.ref,
															status: e.target
																.value as Reason['status'],
															note: m?.note ?? '',
														},
													}))
												}
											>
												<option value="">Not marked</option>
												<option value="supported">Supported</option>
												<option value="unexplained">Unexplained</option>
											</select>
										</td>
										<td>
											<input
												className={styles.select}
												aria-label={`${x.driver}: note`}
												disabled={!can('reasons') || !m}
												placeholder={
													m?.status === 'unexplained' ? 'Needed' : ''
												}
												value={m?.note ?? ''}
												onChange={(e) =>
													m &&
													setMarks((o) => ({
														...o,
														[x.driver]: { ...m, note: e.target.value },
													}))
												}
											/>
										</td>
									</tr>
								);
							})}
						</tbody>
					</table>
				</div>
				{can('reasons') && (
					<div>
						<button
							type="button"
							className={styles.ghost}
							disabled={Object.keys(marks).length === 0}
							onClick={() =>
								send({
									step: 'reasons',
									reasons: d.drivers
										.map((x) => mark(x.driver))
										.filter((m): m is Reason => !!m),
								}).then(() => setMarks({}))
							}
						>
							Save the reasons
						</button>
					</div>
				)}

				<p className={styles.h3}>Commentary</p>
				{can('commentary') ? (
					<>
						<textarea
							className={styles.textarea}
							aria-label="Commentary"
							value={draft}
							onChange={(e) => setText(e.target.value)}
							placeholder="What changed, why, temporary or structural, full-year effect, action"
						/>
						<div>
							<button
								type="button"
								className={styles.primary}
								disabled={draft.trim().length < 20}
								onClick={() =>
									send({
										step: 'commentary',
										text: draft,
										// the marked driver rows, else the case itself (its revision's figures)
										sources: ((refs) =>
											refs.length ? refs : [`fpa_variance_case:${d.id}`])(
											(d.review.reasons ?? [])
												.map((r) => r.ref)
												.filter(Boolean),
										),
									}).then(() => setText(null))
								}
							>
								Save the commentary
							</button>
						</div>
					</>
				) : (
					<p className={styles.muted} data-no-translate>
						{d.review.commentary ?? 'No commentary yet.'}
					</p>
				)}
				{d.review.commentary_by_name && (
					<p className={styles.small}>
						Written by {d.review.commentary_by_name} · sources:{' '}
						{(d.review.sources ?? [])
							.map((s) => d.drivers.find((x) => x.ref === s)?.driver ?? s)
							.join(', ')}
					</p>
				)}

				<p className={styles.h3}>Budget owner</p>
				{d.review.owner_request ? (
					<p className={styles.muted} data-no-translate>
						Asked {d.review.owner_request.owner_name}: “
						{d.review.owner_request.question}”
						{d.review.owner_answer
							? ` — answer: “${d.review.owner_answer.text}”`
							: ' — no answer yet'}
					</p>
				) : (
					<p className={styles.muted}>No question to a budget owner.</p>
				)}
				{can('ask_owner') && (
					<div className={styles.row}>
						<select
							className={styles.select}
							aria-label="Budget owner"
							value={owner}
							onChange={(e) => setOwner(e.target.value)}
						>
							<option value="">Choose a budget owner</option>
							{d.budget_owners.map((o) => (
								<option key={o.id} value={o.id}>
									{o.name}
								</option>
							))}
						</select>
						<input
							className={styles.select}
							aria-label="Question"
							placeholder="Your question"
							value={question}
							onChange={(e) => setQuestion(e.target.value)}
						/>
						<button
							type="button"
							className={styles.ghost}
							disabled={!owner || question.trim().length < 10}
							onClick={() => send({ step: 'ask_owner', owner, question })}
						>
							Ask
						</button>
					</div>
				)}
				{can('owner_answer') && (
					<div className={styles.row}>
						<textarea
							className={styles.textarea}
							aria-label="Your answer"
							value={answer}
							onChange={(e) => setAnswer(e.target.value)}
						/>
						<button
							type="button"
							className={styles.primary}
							disabled={answer.trim().length < 10}
							onClick={() => send({ step: 'owner_answer', text: answer })}
						>
							Answer
						</button>
					</div>
				)}

				<p className={styles.h3}>Acceptance · G1 (Head of FP&amp;A)</p>
				{d.state === 'closed' ? (
					<p className={styles.muted}>Accepted by {d.review.accepted_by_name}.</p>
				) : d.blockers_to_accept.length ? (
					<p className={styles.small}>Not ready: {d.blockers_to_accept.join('; ')}.</p>
				) : (
					<p className={styles.small}>Ready for the Head of FP&amp;A.</p>
				)}
				{d.review.return_reason && d.state !== 'closed' && (
					<p className={styles.note} data-no-translate>
						Returned by {d.review.returned_by_name}: “{d.review.return_reason}”
					</p>
				)}
				{(can('accept') || can('return')) && (
					<div className={styles.row}>
						{can('accept') && (
							<button
								type="button"
								className={styles.primary}
								disabled={d.blockers_to_accept.length > 0}
								onClick={() => send({ step: 'accept' })}
							>
								Accept
							</button>
						)}
						{can('return') && (
							<>
								<input
									className={styles.select}
									aria-label="Reason to return"
									placeholder="Reason to return"
									value={why}
									onChange={(e) => setWhy(e.target.value)}
								/>
								<button
									type="button"
									className={styles.ghost}
									disabled={why.trim().length < 10}
									onClick={() => send({ step: 'return', reason: why })}
								>
									Return with a reason
								</button>
							</>
						)}
					</div>
				)}

				<p className={styles.h3}>Revisions</p>
				<ol className={styles.list}>
					{d.revisions.map((r) => (
						<li key={r.revision} className={styles.small}>
							Revision {r.revision} · variance {signed(r.variance)} · {r.reason} ·{' '}
							{r.created_at.slice(0, 10)}
						</li>
					))}
				</ol>
			</div>
		</Dialog>
	);
}
