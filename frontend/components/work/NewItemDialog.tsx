'use client';

/* A new piece of work by hand: a task, an investigation or an evidence request. Decisions and approvals come from a
   process step, never from here. */

import { useState } from 'react';
import { Dialog } from '@/components/fpa/ui';
import { workApi } from './api';
import type { Person, WorkItem } from './types';
import { ErrorBox, day, personName } from './ui';
import styles from './work.module.css';

/** "20/11/2026" (day first, as the organisations write it) → "2026-11-20", or null when it is not a real date. */
function parseDay(v: string): string | null {
	const m = v.trim().match(/^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$/);
	if (!m) return null;
	const [d, mo, y] = [Number(m[1]), Number(m[2]), Number(m[3])];
	const dt = new Date(Date.UTC(y, mo - 1, d));
	if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d)
		return null;
	return `${y}-${String(mo).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}

export function NewItemDialog({
	people,
	canAssign,
	onClose,
	onCreated,
	projectId,
}: {
	people: Person[];
	canAssign: boolean;
	onClose: () => void;
	onCreated: (it: WorkItem) => void;
	projectId?: string;
}) {
	const [title, setTitle] = useState('');
	const [description, setDescription] = useState('');
	const [type, setType] = useState('task');
	const [due, setDue] = useState('');
	const [priority, setPriority] = useState(0);
	const [owner, setOwner] = useState('');
	const [error, setError] = useState<unknown>(null);
	const [busy, setBusy] = useState(false);
	// the due date is typed day first (dd/mm/yyyy), not in the browser's US order; the readable date shows under it
	const dueIso = due.trim() ? parseDay(due) : null;
	const dueBad = !!due.trim() && !dueIso;
	const save = async () => {
		setBusy(true);
		try {
			const it = await workApi.create({
				title,
				description,
				type,
				due_at: dueIso ? new Date(`${dueIso}T17:00:00`).toISOString() : null,
				priority,
				owner_id: owner || null,
				project_id: projectId ?? null,
			});
			onCreated(it);
		} catch (e) {
			setError(e);
		} finally {
			setBusy(false);
		}
	};
	return (
		<Dialog
			title="New work item"
			sub="A task, an investigation or an evidence request."
			onClose={onClose}
		>
			<div className="flex flex-col gap-3">
				<label className={styles.label}>
					Title
					<input
						className={styles.input}
						value={title}
						autoFocus
						onChange={(e) => setTitle(e.target.value)}
						maxLength={200}
					/>
				</label>
				<label className={styles.label}>
					What needs doing
					<textarea
						className={styles.textarea}
						value={description}
						onChange={(e) => setDescription(e.target.value)}
					/>
				</label>
				<div className={styles.row}>
					<label className={styles.label}>
						Kind
						<select
							className={styles.select}
							value={type}
							onChange={(e) => setType(e.target.value)}
						>
							<option value="task">Task</option>
							<option value="investigation">Investigation</option>
							<option value="evidence_request">Evidence request</option>
						</select>
					</label>
					<label className={styles.label}>
						Due
						<input
							className={styles.input}
							type="text"
							inputMode="numeric"
							placeholder="dd/mm/yyyy"
							aria-describedby="new-item-due"
							aria-invalid={dueBad}
							value={due}
							onChange={(e) => setDue(e.target.value)}
						/>
						<span id="new-item-due" className={styles.small}>
							{dueBad
								? 'Write the date as day/month/year.'
								: dueIso
									? day(dueIso)
									: '\u00a0'}
						</span>
					</label>
					<label className={styles.label}>
						Priority
						<select
							className={styles.select}
							value={priority}
							onChange={(e) => setPriority(Number(e.target.value))}
						>
							<option value={0}>No priority</option>
							<option value={1}>Urgent</option>
							<option value={2}>High</option>
							<option value={3}>Medium</option>
							<option value={4}>Low</option>
						</select>
					</label>
					{canAssign && (
						<label className={styles.label}>
							Owner
							<select
								className={styles.select}
								value={owner}
								onChange={(e) => setOwner(e.target.value)}
							>
								<option value="">Me</option>
								{people.map((p) => (
									<option key={p.id} value={p.id}>
										{personName(p, 'Someone')}
									</option>
								))}
							</select>
						</label>
					)}
				</div>
				<ErrorBox error={error} />
				<div className={styles.row}>
					<button
						type="button"
						className={styles.primary}
						disabled={busy || title.trim().length < 3 || dueBad}
						onClick={() => void save()}
					>
						Create
					</button>
					<button type="button" className={styles.ghost} onClick={onClose}>
						Cancel
					</button>
				</div>
			</div>
		</Dialog>
	);
}
