'use client';

/* Next to the model and visuals pickers: the tools a question may use (ADR-20). Auto is the normal routing; choosing
   tools limits the question to them, enforced by the API. Tools the organisation switched off in Admin → Tools are
   shown disabled with the reason. The choice is kept per person on the server; the chosen tools show as chips. */

import { useEffect, useRef, useState } from 'react';
import { loadTools, saveTools, useTools } from '@/lib/chat/toolPick';
import { plainError } from '@/lib/failText';

export function ToolPicker() {
	const { tools, selected, loaded } = useTools();
	const [open, setOpen] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const ref = useRef<HTMLDivElement>(null);
	useEffect(() => {
		void loadTools('en');
	}, []);
	useEffect(() => {
		if (!open) return;
		const away = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOpen(false);
		const esc = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
		window.addEventListener('mousedown', away);
		window.addEventListener('keydown', esc);
		return () => {
			window.removeEventListener('mousedown', away);
			window.removeEventListener('keydown', esc);
		};
	}, [open]);
	if (!loaded || tools.length === 0) return null;
	const title = (id: string) => tools.find((t) => t.id === id)?.title ?? id;
	const save = async (next: string[]) => {
		setError(null);
		try {
			await saveTools(next);
		} catch (e) {
			setError(plainError(e));
		}
	};
	const toggle = (id: string) =>
		void save(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);
	const label = selected.length === 0 ? 'Auto' : selected.length === 1 ? title(selected[0]) : `${selected.length} tools`;
	return (
		<div className="ff-model" ref={ref}>
			<button
				type="button"
				className="ff-model-pill"
				aria-haspopup="dialog"
				aria-expanded={open}
				aria-label={`Tools: ${selected.length ? selected.map(title).join(', ') : 'Auto'}`}
				title="Which tools a question may use"
				onClick={() => setOpen((o) => !o)}
			>
				Tools · {label}
				<svg viewBox="0 0 12 12" width="10" height="10" aria-hidden="true">
					<path d="M3 4.5 6 7.5 9 4.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
				</svg>
			</button>
			{open && (
				<div className="ff-model-pop ff-tools-pop" role="dialog" aria-label="Tools">
					<div className="ff-model-list ff-tools-list">
						<div className="ff-model-group" role="group" aria-label="Tools">
							<button
								type="button"
								aria-pressed={selected.length === 0}
								className={`ff-model-item ff-tools-item ${selected.length === 0 ? 'ff-model-on' : ''}`}
								onClick={() => void save([])}
							>
								<span>Auto</span>
								<span className="ff-model-sub-note">The chat picks data, documents or definitions for each question.</span>
							</button>
							{tools.map((t) => {
								const on = selected.includes(t.id);
								return (
									<button
										key={t.id}
										type="button"
										aria-pressed={on}
										disabled={!t.available}
										className={`ff-model-item ff-tools-item ${on ? 'ff-model-on' : ''}`}
										onClick={() => toggle(t.id)}
									>
										<span className="ff-tools-name">
											<span className="ff-tools-box" aria-hidden="true">
												{on ? '✓' : ''}
											</span>
											{t.title}
										</span>
										<span className="ff-model-sub-note">{t.available ? t.detail : t.reason}</span>
									</button>
								);
							})}
						</div>
						<p className="ff-model-sub-note">
							Only the chosen tools answer. Data alone means the question is about your data.
						</p>
						{error && (
							<p className="ff-model-sub-note" role="alert" style={{ color: 'var(--ff-danger, #e5484d)' }}>
								{error}
							</p>
						)}
					</div>
				</div>
			)}
		</div>
	);
}

/** The chosen tools as chips above the composer's buttons, each removable, with one click back to Auto. */
export function ToolChips() {
	const { tools, selected, loaded } = useTools();
	if (!loaded || selected.length === 0) return null;
	const title = (id: string) => tools.find((t) => t.id === id)?.title ?? id;
	const save = (next: string[]) => void saveTools(next).catch(() => undefined);
	return (
		<div className="ff-tool-chips" role="group" aria-label="Chosen tools">
			{selected.map((id) => (
				<span key={id} className="ff-tool-chip">
					{title(id)}
					<button
						type="button"
						aria-label={`Remove ${title(id)}`}
						onClick={() => save(selected.filter((x) => x !== id))}
					>
						×
					</button>
				</span>
			))}
			<button type="button" className="ff-tool-auto" onClick={() => save([])}>
				Back to Auto
			</button>
		</div>
	);
}
