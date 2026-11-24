'use client';

/* A new task: what to do, its priority and labels, who does it — and, for the agent, whether it starts now. */

import { useEffect, useRef, useState } from 'react';
import { tasksApi } from './api';
import { PriorityIcon, StatusIcon } from './icons';
import { PRIORITY_LABEL, STATUSES, STATUS_LABEL, type NewTask, type Person, type Status, type Task } from './types';
import styles from './tasks.module.css';

const SUGGESTED = ['Report', 'Data', 'Email', 'Research'];

export function NewTaskDialog({
	initial,
	people,
	agentName,
	onClose,
	onCreated,
}: {
	initial: Partial<NewTask>;
	people?: Person[];
	agentName?: string;
	onClose: () => void;
	onCreated: (t: Task) => void;
}) {
	const [title, setTitle] = useState(initial.title ?? '');
	const [description, setDescription] = useState(initial.description ?? '');
	const [status, setStatus] = useState<Status>(initial.status ?? 'todo');
	const [priority, setPriority] = useState(initial.priority ?? 0);
	const [labels, setLabels] = useState<string[]>(initial.labels ?? []);
	const [labelDraft, setLabelDraft] = useState('');
	const [assignee, setAssignee] = useState(initial.assignee ?? 'agent');
	const [start, setStart] = useState(initial.start ?? true);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const [list, setList] = useState<{ people: Person[]; agent: string } | null>(people ? { people, agent: agentName ?? 'Agent' } : null);
	const titleRef = useRef<HTMLInputElement>(null);

	useEffect(() => {
		titleRef.current?.focus();
		if (!list) {
			tasksApi
				.list('mine')
				.then((d) => setList({ people: d.people, agent: d.agent.name }))
				.catch(() => setList({ people: [], agent: 'Agent' }));
		}
		const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
		window.addEventListener('keydown', onKey);
		return () => window.removeEventListener('keydown', onKey);
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, []);

	const addLabel = (l: string) => {
		const v = l.trim().slice(0, 40);
		if (v && !labels.includes(v) && labels.length < 8) setLabels([...labels, v]);
		setLabelDraft('');
	};

	const submit = () => {
		if (!title.trim() || busy) return;
		setBusy(true);
		setError(null);
		tasksApi
			.create({ title: title.trim(), description, priority, labels, assignee, start: assignee === 'agent' && start, status })
			.then(onCreated)
			.catch((e: unknown) => setError(e instanceof Error ? e.message : 'The task was not created'))
			.finally(() => setBusy(false));
	};

	return (
		<div className={styles.modalWrap} role="dialog" aria-modal="true" aria-label="New task">
			<button type="button" className={styles.scrim} aria-label="Close" onClick={onClose} />
			<form
				className={styles.modal}
				onSubmit={(e) => {
					e.preventDefault();
					submit();
				}}
				onKeyDown={(e) => {
					if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') submit();
				}}
			>
				<p className={styles.eyebrow}>New task</p>
				<input ref={titleRef} className={styles.modalTitle} placeholder="What should be done?" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
				<textarea
					className={styles.modalDesc}
					placeholder="Details: the scope, the period, who it is for, what to deliver (a report, an email draft, a page)…"
					rows={5}
					maxLength={8000}
					value={description}
					onChange={(e) => setDescription(e.target.value)}
				/>
				<div className={styles.props}>
					<label className={styles.prop}>
						<StatusIcon status={status} />
						<select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value as Status)} disabled={assignee === 'agent' && start}>
							{STATUSES.map((s) => (
								<option key={s} value={s}>
									{STATUS_LABEL[s]}
								</option>
							))}
						</select>
					</label>
					<label className={styles.prop}>
						<PriorityIcon priority={priority} />
						<select aria-label="Priority" value={priority} onChange={(e) => setPriority(Number(e.target.value))}>
							{[0, 1, 2, 3, 4].map((p) => (
								<option key={p} value={p}>
									{PRIORITY_LABEL[p]}
								</option>
							))}
						</select>
					</label>
					<label className={styles.prop}>
						<span aria-hidden>👤</span>
						<select aria-label="Assignee" value={assignee} onChange={(e) => setAssignee(e.target.value)}>
							<option value="agent">{list?.agent ?? 'Agent'} (agent)</option>
							{(list?.people ?? []).map((p) => (
								<option key={p.id} value={p.id}>
									{p.name || p.email}
								</option>
							))}
						</select>
					</label>
				</div>
				<div className={styles.labelEdit}>
					{labels.map((l) => (
						<button key={l} type="button" className={styles.labelX} onClick={() => setLabels(labels.filter((x) => x !== l))} aria-label={`Remove label ${l}`}>
							<span data-no-translate>{l}</span> ×
						</button>
					))}
					<input
						aria-label="Add a label"
						placeholder="Add a label"
						value={labelDraft}
						maxLength={40}
						onChange={(e) => setLabelDraft(e.target.value)}
						onKeyDown={(e) => {
							if (e.key === 'Enter' || e.key === ',') {
								e.preventDefault();
								addLabel(labelDraft);
							}
						}}
					/>
					{SUGGESTED.filter((s) => !labels.includes(s)).map((s) => (
						<button key={s} type="button" className={styles.labelSuggest} onClick={() => addLabel(s)}>
							+ {s}
						</button>
					))}
				</div>
				{assignee === 'agent' && (
					<label className={styles.check}>
						<input type="checkbox" checked={start} onChange={(e) => setStart(e.target.checked)} />
						<span>Start now: hand it to the agent straight away</span>
					</label>
				)}
				{error && <p className={styles.error}>{error}</p>}
				<div className={styles.modalActions}>
					<span className={styles.muted}>⌘↵ to create</span>
					<button type="button" className={styles.ghost} onClick={onClose}>
						Cancel
					</button>
					<button type="submit" className={styles.primary} disabled={!title.trim() || busy}>
						{busy ? 'Creating…' : assignee === 'agent' && start ? 'Create and start' : 'Create task'}
					</button>
				</div>
			</form>
		</div>
	);
}
