'use client';

/* Next to the model picker: how the chat draws answers. Standard (OpenUI pages from checked components) or
   Interactive (an interactive view written per answer). The same setting as Personalisation → Visuals. */

import { useEffect, useRef, useState } from 'react';
import { refreshPersonal, usePersonal } from '@/lib/personal/usePersonal';

const CHOICES = [
	{ id: 'openui', name: 'Standard', text: 'Pages from checked components: cards, charts, tables. Fast and consistent.' },
	{ id: 'oiu', name: 'Interactive', text: 'An interactive view written for each answer, with figures read from the answer.' },
] as const;

export function VisualPicker() {
	const personal = usePersonal();
	const [open, setOpen] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const ref = useRef<HTMLDivElement>(null);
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
	if (!personal) return null;
	const current = CHOICES.find((c) => c.id === personal.renderer) ?? CHOICES[0];
	const pick = async (id: (typeof CHOICES)[number]['id']) => {
		setError(null);
		const res = await fetch('/api/me/profile', {
			method: 'PUT',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ renderer: id }),
		}).catch(() => null);
		if (!res?.ok) {
			setError('Not saved, try again');
			return;
		}
		await refreshPersonal();
		setOpen(false);
	};
	return (
		<div className="ff-model" ref={ref}>
			<button
				type="button"
				className="ff-model-pill"
				aria-haspopup="dialog"
				aria-expanded={open}
				title="How the chat draws answers"
				onClick={() => setOpen((o) => !o)}
			>
				Visuals · {current.name}
				<svg viewBox="0 0 12 12" width="10" height="10" aria-hidden="true">
					<path d="M3 4.5 6 7.5 9 4.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
				</svg>
			</button>
			{open && (
				<div className="ff-model-pop" role="dialog" aria-label="Visuals">
					<div className="ff-model-list" style={{ width: 300 }}>
						<div className="ff-model-group" role="radiogroup" aria-label="Visuals">
							{CHOICES.map((c) => (
								<button
									key={c.id}
									type="button"
									role="radio"
									aria-checked={c.id === current.id}
									className={`ff-model-item ${c.id === current.id ? 'ff-model-on' : ''}`}
									style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 2 }}
									onClick={() => void pick(c.id)}
								>
									<span>{c.name}</span>
									<span className="ff-model-sub-note" style={{ margin: 0, fontWeight: 400 }}>
										{c.text}
									</span>
								</button>
							))}
						</div>
						<p className="ff-model-note">Each answer also has a switch for bars, line, donut or table.</p>
						{error && <p className="ff-model-note" style={{ color: 'var(--ff-bad-text)' }}>{error}</p>}
					</div>
				</div>
			)}
		</div>
	);
}
