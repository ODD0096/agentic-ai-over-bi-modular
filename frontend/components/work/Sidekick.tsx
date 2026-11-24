'use client';

/* The task-scoped Chief of Staff (spec §9.3; the component keeps its earlier name, Sidekick): a conversation about
   one work item. The browser sends only the item id and the message; the API builds the context, answers from the evidence, cites it as [E3] and reports any figure it
   could not find in the cited evidence. A citation opens that evidence in the Evidence tab. */

import { useEffect, useRef, useState } from 'react';
import { workApi } from './api';
import type { ChatMessage } from './types';
import { ErrorBox } from './ui';
import styles from './work.module.css';

const SUGGESTED = [
	'What drives this decision?',
	'What evidence is missing?',
	'What happens after each option?',
];

/** The answer as text, with **bold** and line breaks kept and [E3] turned into evidence links. */
function Body({ m, onCite }: { m: ChatMessage; onCite: (evidenceId: string) => void }) {
	const parts = m.body.split(/(\[E\d+\]|\*\*[^*]+\*\*)/g);
	return (
		<>
			{parts.map((p, i) => {
				const c = m.citations.find((x) => `[${x.marker}]` === p);
				if (c)
					return (
						<button
							key={i}
							type="button"
							className={styles.cite}
							onClick={() => onCite(c.evidence_id)}
							title={`${c.source_type} · ${c.locator}`}
						>
							{c.marker}
						</button>
					);
				if (p.startsWith('**') && p.endsWith('**') && p.length > 4)
					return <b key={i}>{p.slice(2, -2)}</b>;
				return <span key={i}>{p}</span>;
			})}
		</>
	);
}

export function Sidekick({
	itemId,
	onCite,
	onClose,
	onAlternative,
	canAlternative,
}: {
	itemId: string;
	onCite: (evidenceId: string) => void;
	onClose: () => void;
	onAlternative: () => void;
	canAlternative: boolean;
}) {
	const [msgs, setMsgs] = useState<ChatMessage[]>([]);
	const [text, setText] = useState('');
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<unknown>(null);
	const log = useRef<HTMLDivElement>(null);
	useEffect(() => {
		setMsgs([]);
		workApi
			.chatHistory(itemId)
			.then((d) => setMsgs(d.messages))
			.catch(setError);
	}, [itemId]);
	useEffect(() => {
		log.current?.scrollTo({ top: log.current.scrollHeight });
	}, [msgs, busy]);
	const send = async (message: string) => {
		if (!message.trim()) return;
		setBusy(true);
		setError(null);
		setMsgs((m) => [
			...m,
			{
				id: -Date.now(),
				role: 'user',
				body: message,
				citations: [],
				ungrounded: [],
				created_at: new Date().toISOString(),
			},
		]);
		setText('');
		try {
			const reply = await workApi.chat(itemId, message);
			setMsgs((m) => [...m, reply]);
		} catch (e) {
			setError(e);
		} finally {
			setBusy(false);
		}
	};
	return (
		<aside className={styles.chat} aria-label="Discuss with AI">
			<div className={`${styles.chatHead} ${styles.spread}`}>
				<div>
					<p className={styles.h3}>Discuss with AI</p>
					<p className={styles.small}>About this item only. It explains; you decide.</p>
				</div>
				<button type="button" className={styles.ghost} onClick={onClose}>
					Close
				</button>
			</div>
			<div className={styles.chatLog} ref={log} aria-live="polite">
				{!msgs.length && (
					<div className={styles.stack}>
						<p className={styles.muted}>
							Ask about the evidence, the options or what is missing.
						</p>
						<div className={styles.row}>
							{SUGGESTED.map((s) => (
								<button
									key={s}
									type="button"
									className={styles.ghost}
									onClick={() => void send(s)}
								>
									{s}
								</button>
							))}
						</div>
					</div>
				)}
				{msgs.map((m) => (
					<div key={m.id} className={m.role === 'user' ? styles.msgUser : styles.msgAi}>
						{m.role === 'user' ? m.body : <Body m={m} onCite={onCite} />}
						{m.ungrounded?.length > 0 && (
							<div className={styles.warn} style={{ marginTop: 6 }}>
								Not found in the evidence: {m.ungrounded.join(', ')}. Treat these as
								unverified.
							</div>
						)}
					</div>
				))}
				{busy && <p className={styles.muted}>Reading the evidence…</p>}
				<ErrorBox error={error} />
			</div>
			<div className={styles.stack} style={{ padding: '0 12px' }}>
				{canAlternative && (
					<button type="button" className={styles.link} onClick={onAlternative}>
						Suggest another option
					</button>
				)}
			</div>
			<form
				className={styles.chatInput}
				onSubmit={(e) => {
					e.preventDefault();
					void send(text);
				}}
			>
				<input
					className={styles.input}
					style={{ flex: 1 }}
					value={text}
					onChange={(e) => setText(e.target.value)}
					placeholder="Ask about this item"
					aria-label="Message"
					maxLength={2000}
				/>
				<button type="submit" className={styles.primary} disabled={busy || !text.trim()}>
					Send
				</button>
			</form>
		</aside>
	);
}
