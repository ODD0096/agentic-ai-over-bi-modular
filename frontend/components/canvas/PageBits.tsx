'use client';

/* Small pieces of a page: who is here (people and the agent at work), the save state, sharing a
   space with colleagues, and adding a page to a (shared) space. */

import { useEffect, useState } from 'react';
import { AgentAvatar } from '@/components/personal/agents';
import {
	canvasApi,
	colourOf,
	initials,
	type AgentInfo,
	type Member,
	type Person,
	type Role,
	type SpaceSummary,
} from '@/lib/canvas/api';
import type { PresenceEntry, SaveState } from './CanvasEditor';
import styles from './canvas.module.css';

export function Presence({
	list,
	meName,
	agent,
}: {
	list: PresenceEntry[];
	meName: string;
	agent: AgentInfo;
}) {
	const people = new Map<string, PresenceEntry>();
	for (const e of list) if (!people.has(e.name)) people.set(e.name, e);
	const working = list.find((e) => e.agent)?.agent;
	const shown = [...people.values()].slice(0, 5);
	return (
		<div className={styles.presence} aria-label="On this page">
			{working && (
				<span className={styles.presenceAgent} title={`${working.name} is ${working.task}`}>
					<AgentAvatar look={working.look ?? agent.look} size={28} />
					<span className={styles.pulseDot} aria-hidden />
					<span className={styles.presenceTask}>
						<b data-no-translate>{working.name}</b> is {working.task}…
					</span>
				</span>
			)}
			{shown.map((e) => (
				<span
					key={e.key}
					className={styles.avatar}
					style={{ background: e.color }}
					title={e.name === meName ? `${e.name} (you)` : e.name}
				>
					{initials(e.name)}
				</span>
			))}
			{people.size > shown.length && (
				<span className={styles.avatarMore}>+{people.size - shown.length}</span>
			)}
		</div>
	);
}

const SAVE_TEXT: Record<SaveState, string> = {
	connecting: 'Connecting…',
	saved: 'Saved',
	saving: 'Saving…',
	offline: 'Offline — your edits are kept',
	denied: 'No access to this page',
};
export function SaveBadge({ state }: { state: SaveState }) {
	return (
		<span
			className={`${styles.save} ${state === 'offline' || state === 'denied' ? styles.saveWarn : ''}`}
			role="status"
			aria-live="polite"
		>
			<span className={styles.saveDot} data-state={state} aria-hidden />
			{SAVE_TEXT[state]}
		</span>
	);
}

/** Share a space: colleagues and their role (owner / editor / viewer). */
export function ShareDialog({
	spaceId,
	personal,
	onClose,
}: {
	spaceId: number;
	personal: boolean;
	onClose: () => void;
}) {
	const [members, setMembers] = useState<Member[]>([]);
	const [role, setRole] = useState<Role>('viewer');
	const [people, setPeople] = useState<Person[]>([]);
	const [pick, setPick] = useState('');
	const [newRole, setNewRole] = useState<Role>('editor');
	const [error, setError] = useState<string | null>(null);

	const load = () =>
		canvasApi
			.space(spaceId)
			.then((s) => {
				setMembers(s.members);
				setRole(s.role);
			})
			.catch((e: unknown) => setError(e instanceof Error ? e.message : 'Not available'));
	useEffect(() => {
		load();
		canvasApi
			.people()
			.then(setPeople)
			.catch(() => setPeople([]));
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [spaceId]);

	const owner = role === 'owner';
	const candidates = people.filter((p) => !members.some((m) => m.user_id === p.id));
	const act = (fn: () => Promise<unknown>) =>
		fn()
			.then(load)
			.catch((e: unknown) =>
				setError(e instanceof Error ? e.message : 'The change was not saved'),
			);

	return (
		<div className={styles.dialogBack} onClick={onClose} role="presentation">
			<div
				className={styles.dialog}
				role="dialog"
				aria-modal="true"
				aria-label="Share"
				onClick={(e) => e.stopPropagation()}
			>
				<div className={styles.dialogHead}>
					<b>Share</b>
					<button
						type="button"
						className={styles.iconBtn}
						onClick={onClose}
						aria-label="Close"
					>
						×
					</button>
				</div>
				{personal ? (
					<p className={styles.muted}>
						Your own canvas is private. Add this page to a shared space to work on it
						with colleagues and the agent.
					</p>
				) : (
					<>
						{error && <p className={styles.errMsg}>{error}</p>}
						<ul className={styles.memberList}>
							{members.map((m) => (
								<li key={m.user_id}>
									<span
										className={styles.avatarSm}
										style={{ background: colourOf(`person:${m.user_id}`) }}
										aria-hidden
									>
										{initials(m.name)}
									</span>
									<span className={styles.memberName}>
										<b data-no-translate>{m.name}</b>
										<small data-no-translate>{m.email}</small>
									</span>
									{owner ? (
										<select
											aria-label={`Role of ${m.name}`}
											value={m.role}
											onChange={(e) =>
												act(() =>
													canvasApi.setMember(
														spaceId,
														m.user_id,
														e.target.value as Role,
													),
												)
											}
										>
											<option value="owner">Owner</option>
											<option value="editor">Editor</option>
											<option value="viewer">Viewer</option>
										</select>
									) : (
										<em className={styles.tag}>{m.role}</em>
									)}
									{owner && (
										<button
											type="button"
											className={styles.linkMuted}
											onClick={() =>
												act(() =>
													canvasApi.removeMember(spaceId, m.user_id),
												)
											}
										>
											Remove
										</button>
									)}
								</li>
							))}
						</ul>
						{owner && (
							<div className={styles.addMember}>
								<select
									aria-label="Colleague"
									value={pick}
									onChange={(e) => setPick(e.target.value)}
								>
									<option value="">
										{candidates.length
											? 'Add a colleague…'
											: 'Everyone is already here'}
									</option>
									{candidates.map((p) => (
										<option key={p.id} value={p.id}>
											{p.name} ({p.email})
										</option>
									))}
								</select>
								<select
									aria-label="Role"
									value={newRole}
									onChange={(e) => setNewRole(e.target.value as Role)}
								>
									<option value="editor">Editor</option>
									<option value="viewer">Viewer</option>
									<option value="owner">Owner</option>
								</select>
								<button
									type="button"
									className={styles.primarySm}
									disabled={!pick}
									onClick={() =>
										act(async () => {
											await canvasApi.setMember(spaceId, pick, newRole);
											setPick('');
										})
									}
								>
									Add
								</button>
							</div>
						)}
						<p className={styles.muted}>
							Members open, edit and comment live together; viewers can read and
							comment. Your agent works in every space you are in.
						</p>
					</>
				)}
			</div>
		</div>
	);
}

/** Add a page to a space (it moves there; shared spaces are where colleagues join in). */
export function AddToSpaceDialog({
	pageId,
	currentSpace,
	onClose,
	onMoved,
}: {
	pageId: number;
	currentSpace: number;
	onClose: () => void;
	onMoved: (spaceId: number) => void;
}) {
	const [spaces, setSpaces] = useState<SpaceSummary[]>([]);
	const [name, setName] = useState('');
	const [error, setError] = useState<string | null>(null);
	useEffect(() => {
		canvasApi
			.me()
			.then((m) =>
				setSpaces(m.spaces.filter((s) => s.id !== currentSpace && s.role !== 'viewer')),
			)
			.catch(() => setSpaces([]));
	}, [currentSpace]);
	const move = (spaceId: number) =>
		canvasApi
			.patchPage(pageId, { space_id: spaceId })
			.then(() => onMoved(spaceId))
			.catch((e: unknown) =>
				setError(e instanceof Error ? e.message : 'The page was not moved'),
			);
	return (
		<div className={styles.dialogBack} onClick={onClose} role="presentation">
			<div
				className={styles.dialog}
				role="dialog"
				aria-modal="true"
				aria-label="Add to a shared canvas"
				onClick={(e) => e.stopPropagation()}
			>
				<div className={styles.dialogHead}>
					<b>Add to a shared canvas</b>
					<button
						type="button"
						className={styles.iconBtn}
						onClick={onClose}
						aria-label="Close"
					>
						×
					</button>
				</div>
				{error && <p className={styles.errMsg}>{error}</p>}
				<ul className={styles.spacePick}>
					{spaces.map((s) => (
						<li key={s.id}>
							<button type="button" onClick={() => move(s.id)}>
								<span className={styles.spaceIcon} aria-hidden>
									{s.personal ? '✦' : s.name.slice(0, 1).toUpperCase()}
								</span>
								<span data-no-translate>{s.name}</span>
								<small>
									{s.members} {s.members === 1 ? 'member' : 'members'}
								</small>
							</button>
						</li>
					))}
				</ul>
				<form
					className={styles.addMember}
					onSubmit={(e) => {
						e.preventDefault();
						if (!name.trim()) return;
						canvasApi
							.createSpace(name.trim())
							.then((s) => move(s.id))
							.catch((err: unknown) =>
								setError(
									err instanceof Error
										? err.message
										: 'The shared canvas was not made',
								),
							);
					}}
				>
					<input
						aria-label="Name of the new shared canvas"
						placeholder="Name, e.g. FY27 budget review"
						value={name}
						maxLength={80}
						onChange={(e) => setName(e.target.value)}
					/>
					<button type="submit" className={styles.primarySm} disabled={!name.trim()}>
						Create and add
					</button>
				</form>
			</div>
		</div>
	);
}
