'use client';

/* The quiet row of actions under an answer, as in ChatGPT: copy, read aloud, thumbs (and the detailed
   rating), share, save to the canvas, and a "…" menu (make it a task for the agent, show the SQL). */

import { useEffect, useRef, useState, type ReactNode } from 'react';
import type { ChatMessage } from '@/types/chat';
import { SaveToCanvas } from '@/components/canvas/CanvasContext';
import { RateAnswer } from '@/components/chatPage/RateAnswer';
import { PinToDashboard } from '@/components/chatPage/PinToDashboard';
import { useAppName } from '@/lib/tenant/context';

/** The answer as plain text: no chart or code fences, no markdown marks. */
export function plainAnswer(content: string): string {
	return content
		.replace(/```[\s\S]*?```/g, '')
		.replace(/!\[[^\]]*\]\([^)]*\)/g, '')
		.replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
		.replace(/[*_`#>]+/g, '')
		.replace(/\n{3,}/g, '\n\n')
		.trim();
}

const Icon = ({ d, label }: { d: string; label: string }) => (
	<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
		<title>{label}</title>
		<path d={d} />
	</svg>
);
const COPY = 'M9 9h10v10H9zM5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1';
const CHECK = 'M5 12l5 5L20 7';
const SHARE = 'M12 3v12M7 8l5-5 5 5M5 14v5a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-5';
const MORE = 'M5 12h.01M12 12h.01M19 12h.01';

export function AnswerActions({
	message,
	question,
	readAloud,
	makeTask,
	sql,
	sqlLabel = 'SQL',
	seconds,
}: {
	/** seconds from the question to the answer */
	seconds?: number;
	message: ChatMessage;
	question: string;
	/** the read-aloud button (voice), when available */
	readAloud?: ReactNode;
	/** the "make it a task" button, when available */
	makeTask?: ReactNode;
	/** the SQL block to show from the menu */
	sql?: ReactNode;
	sqlLabel?: string;
}) {
	const appName = useAppName();
	const [copied, setCopied] = useState(false);
	const [shared, setShared] = useState(false);
	const [menu, setMenu] = useState(false);
	const [showSql, setShowSql] = useState(false);
	const menuRef = useRef<HTMLDivElement>(null);
	const text = plainAnswer(message.content);

	useEffect(() => {
		if (!menu) return;
		const off = (e: MouseEvent) => {
			if (!menuRef.current?.contains(e.target as Node)) setMenu(false);
		};
		const esc = (e: KeyboardEvent) => e.key === 'Escape' && setMenu(false);
		document.addEventListener('mousedown', off);
		document.addEventListener('keydown', esc);
		return () => {
			document.removeEventListener('mousedown', off);
			document.removeEventListener('keydown', esc);
		};
	}, [menu]);

	const copy = async () => {
		try {
			await navigator.clipboard.writeText(text);
			setCopied(true);
			setTimeout(() => setCopied(false), 1500);
		} catch {
			/* clipboard refused */
		}
	};
	const share = async () => {
		const url = window.location.href;
		try {
			if (navigator.share) await navigator.share({ title: question || `${appName} answer`, text: text.slice(0, 280), url });
			else await navigator.clipboard.writeText(url);
			setShared(true);
			setTimeout(() => setShared(false), 1500);
		} catch {
			/* cancelled */
		}
	};

	return (
		<>
			<div className="ff-actions" role="toolbar" aria-label="Answer actions">
				<button type="button" className="ff-act" onClick={copy} title={copied ? 'Copied' : 'Copy'} aria-label={copied ? 'Copied' : 'Copy'}>
					<Icon d={copied ? CHECK : COPY} label="Copy" />
				</button>
				{readAloud}
				<span className="ff-rate-slot">
					<RateAnswer messageId={message.id} question={question} answerText={message.content} />
				</span>
				<button type="button" className="ff-act" onClick={share} title={shared ? 'Link copied' : 'Share'} aria-label="Share">
					<Icon d={shared ? CHECK : SHARE} label="Share" />
				</button>
				<SaveToCanvas message={message} />
				<PinToDashboard message={message} />
				{(makeTask || sql) && (
					<div className="ff-more" ref={menuRef}>
						<button type="button" className="ff-act" aria-haspopup="menu" aria-expanded={menu} onClick={() => setMenu((m) => !m)} title="More" aria-label="More">
							<Icon d={MORE} label="More" />
						</button>
						{menu && (
							<div className="ff-menu" role="menu">
								{makeTask && (
									<div role="menuitem" onClick={() => setMenu(false)}>
										{makeTask}
									</div>
								)}
								{sql && (
									<button
										type="button"
										role="menuitem"
										onClick={() => {
											setShowSql((v) => !v);
											setMenu(false);
										}}
									>
										{showSql ? `Hide ${sqlLabel}` : `Show ${sqlLabel}`}
									</button>
								)}
							</div>
						)}
					</div>
				)}
				{seconds !== undefined && (
					<span className="ff-act-time" title="Time from the question to this answer">
						{seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${seconds % 60}s`}
					</span>
				)}
			</div>
			{showSql && sql && <div className="ff-sql-open">{sql}</div>}
		</>
	);
}
