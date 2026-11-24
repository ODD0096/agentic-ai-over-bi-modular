'use client';

/* Every governance decision needs a written reason. This dialog asks for it inside the app (the browser's own
   prompt() is blocked in embedded browsers and cannot be styled), and resolves with the text or rejects on cancel. */

import { useCallback, useEffect, useRef, useState } from 'react';
import styles from './insights.module.css';
import base from './predict.module.css';

type Ask = {
	title: string;
	hint?: string;
	confirm?: string;
	resolve: (v: string) => void;
	reject: (e: Error) => void;
};

export function useReasonDialog() {
	const [ask, setAsk] = useState<Ask | null>(null);
	const open = useCallback(
		(title: string, opts?: { hint?: string; confirm?: string }) =>
			new Promise<string>((resolve, reject) => setAsk({ title, ...opts, resolve, reject })),
		[],
	);
	const dialog = ask ? (
		<ReasonDialog
			key={ask.title}
			title={ask.title}
			hint={ask.hint}
			confirm={ask.confirm}
			onCancel={() => {
				ask.reject(new Error('Cancelled.'));
				setAsk(null);
			}}
			onConfirm={(v) => {
				ask.resolve(v);
				setAsk(null);
			}}
		/>
	) : null;
	return { askReason: open, reasonDialog: dialog };
}

function ReasonDialog({
	title,
	hint,
	confirm,
	onCancel,
	onConfirm,
}: {
	title: string;
	hint?: string;
	confirm?: string;
	onCancel: () => void;
	onConfirm: (v: string) => void;
}) {
	const [text, setText] = useState('');
	const ref = useRef<HTMLTextAreaElement>(null);
	useEffect(() => {
		ref.current?.focus();
		const esc = (e: KeyboardEvent) => e.key === 'Escape' && onCancel();
		window.addEventListener('keydown', esc);
		return () => window.removeEventListener('keydown', esc);
	}, [onCancel]);
	const ok = text.trim().length >= 8;
	return (
		<div className={styles.modalScrim} onClick={onCancel}>
			<div
				className={styles.modal}
				role="dialog"
				aria-modal="true"
				aria-label={title}
				onClick={(e) => e.stopPropagation()}
			>
				<h2>{title}</h2>
				<p>{hint ?? 'The reason is stored with your name in the audit trail.'}</p>
				<textarea
					ref={ref}
					className={styles.textarea}
					aria-label="Reason"
					value={text}
					placeholder="At least a few words"
					onChange={(e) => setText(e.target.value)}
					onKeyDown={(e) => {
						if (e.key === 'Enter' && (e.metaKey || e.ctrlKey) && ok)
							onConfirm(text.trim());
					}}
				/>
				<div className={styles.spread}>
					<span className={styles.hint}>
						{ok ? '⌘/Ctrl + Enter to confirm' : 'At least 8 characters'}
					</span>
					<div className={styles.row}>
						<button type="button" className={base.btn} onClick={onCancel}>
							Cancel
						</button>
						<button
							type="button"
							className={base.btnPrimary}
							disabled={!ok}
							onClick={() => onConfirm(text.trim())}
						>
							{confirm ?? 'Confirm'}
						</button>
					</div>
				</div>
			</div>
		</div>
	);
}
