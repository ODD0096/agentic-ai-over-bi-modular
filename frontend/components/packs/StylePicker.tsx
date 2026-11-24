'use client';

/* How a report deck's titles and takeaways are written: computed from the data (fastest), a built-in skill, or a prompt
   of your organisation; or add a prompt on the spot. The text is only ever rewritten with figures that are in the
   data (the server checks every number). */

import { useEffect, useState } from 'react';
import styles from './reports.module.css';

type Library = {
	skills: { key: string; name: string; text: string }[];
	prompts: { id: number; name: string; text: string; shared: boolean; mine: boolean }[];
};

export function StylePicker({
	value,
	onChange,
	withDefault = true,
}: {
	value: string;
	onChange: (v: string) => void;
	/** false where the "from the data" choice is made elsewhere (the Export menu's segmented control): the list
	    then holds only the skills and prompts, and the first skill is chosen when none is */
	withDefault?: boolean;
}) {
	const [lib, setLib] = useState<Library | null>(null);
	const [adding, setAdding] = useState(false);
	const [name, setName] = useState('');
	const [text, setText] = useState('');
	const [shared, setShared] = useState(false);
	const [err, setErr] = useState<string | null>(null);
	const [v, setV] = useState(0);
	useEffect(() => {
		let live = true;
		fetch('/api/packs/reports/prompts', { cache: 'no-store' })
			.then((r) => (r.ok ? r.json() : null))
			.then((x) => live && setLib(x))
			.catch(() => live && setLib(null));
		return () => {
			live = false;
		};
	}, [v]);
	useEffect(() => {
		if (!withDefault && !value && lib?.skills[0]) onChange(lib.skills[0].key);
	}, [withDefault, value, lib, onChange]);
	const chosen =
		lib?.skills.find((x) => x.key === value)?.text ??
		lib?.prompts.find((x) => `prompt:${x.id}` === value)?.text ??
		'Titles and takeaways are computed from the data (fastest).';
	return (
		<div className={styles.field}>
			Writing style
			<select
				className={styles.input}
				aria-label="Writing style"
				value={value}
				onChange={(e) =>
					e.target.value === '__new' ? setAdding(true) : onChange(e.target.value)
				}
			>
				{withDefault && <option value="">From the data (fastest)</option>}
				{lib && (
					<optgroup label="Skills">
						{lib.skills.map((x) => (
							<option key={x.key} value={x.key}>
								{x.name}
							</option>
						))}
					</optgroup>
				)}
				{lib && lib.prompts.length > 0 && (
					<optgroup label="Your organisation's prompts">
						{lib.prompts.map((x) => (
							<option key={x.id} value={`prompt:${x.id}`}>
								{x.name}
								{x.shared && !x.mine ? ' (shared)' : ''}
							</option>
						))}
					</optgroup>
				)}
				<option value="__new">+ New prompt…</option>
			</select>
			<span className={styles.muted}>{chosen}</span>
			{adding && (
				<div
					className={styles.group}
					style={{ background: 'var(--ff-surface-2)' }}
					role="group"
					aria-label="New prompt"
				>
					<label className={styles.field}>
						Name
						<input
							className={styles.input}
							value={name}
							onChange={(e) => setName(e.target.value)}
							placeholder="e.g. Management team, short"
						/>
					</label>
					<label className={styles.field}>
						Instruction
						<textarea
							className={styles.input}
							style={{ minHeight: 70 }}
							value={text}
							onChange={(e) => setText(e.target.value)}
							placeholder="e.g. Lead with margin and cost; one sentence per slide; name the site to follow up."
						/>
					</label>
					<label
						className={styles.row}
						style={{ gap: 6, fontSize: '0.84rem', color: 'var(--ff-fg)' }}
					>
						<input
							type="checkbox"
							checked={shared}
							onChange={(e) => setShared(e.target.checked)}
						/>
						Share with my organisation
					</label>
					{err && (
						<span style={{ color: 'var(--ff-bad-text)', fontSize: '0.8rem' }}>
							{err}
						</span>
					)}
					<div className={styles.end}>
						<button
							type="button"
							className={styles.ghost}
							onClick={() => setAdding(false)}
						>
							Cancel
						</button>
						<button
							type="button"
							className={styles.primary}
							disabled={name.trim().length < 3 || text.trim().length < 10}
							onClick={async () => {
								const r = await fetch('/api/packs/reports/prompts', {
									method: 'POST',
									headers: { 'Content-Type': 'application/json' },
									body: JSON.stringify({ name, text, shared }),
								});
								if (!r.ok) {
									setErr('The prompt could not be saved.');
									return;
								}
								const p = await r.json();
								setV((x) => x + 1);
								onChange(`prompt:${p.id}`);
								setAdding(false);
								setName('');
								setText('');
							}}
						>
							Save prompt
						</button>
					</div>
				</div>
			)}
		</div>
	);
}
