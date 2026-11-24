'use client';

/* Click the agent on the empty chat: a small popup with the ten agents. Picking one saves it at once
   (its figure and name; its dialect and voice follow the figure), the rest stays in Personalization. */

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { AGENT_FIGURES, AgentAvatar } from '@/components/personal/agents';
import { refreshPersonal, usePersonal } from '@/lib/personal/usePersonal';

export function AgentPicker({ big = false }: { big?: boolean }) {
	const agent = usePersonal()?.agent;
	const [open, setOpen] = useState(false);
	const [busy, setBusy] = useState<string | null>(null);
	const [error, setError] = useState<string | null>(null);
	const box = useRef<HTMLDivElement>(null);
	const current = agent?.look && agent.look.kind === 'figure' ? agent.look.id : null;

	useEffect(() => {
		if (!open) return;
		const away = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
		const esc = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
		document.addEventListener('mousedown', away);
		document.addEventListener('keydown', esc);
		return () => {
			document.removeEventListener('mousedown', away);
			document.removeEventListener('keydown', esc);
		};
	}, [open]);

	const pick = async (id: string, name: string) => {
		if (!agent || id === current) return setOpen(false);
		setBusy(id);
		setError(null);
		try {
			const res = await fetch('/api/me/agent', {
				method: 'PUT',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					name,
					look: { kind: 'figure', id },
					instructions: agent.instructions,
					memory_allowed: agent.memory_allowed,
				}),
			});
			if (!res.ok) throw new Error();
			await refreshPersonal();
			setOpen(false);
		} catch {
			setError('That agent could not be chosen. Try again.');
		} finally {
			setBusy(null);
		}
	};

	return (
		<div className="ff-picker" ref={box}>
			<button
				type="button"
				className="ff-home-dot"
				aria-haspopup="dialog"
				aria-expanded={open}
				aria-label={`${agent?.name ?? 'Your agent'}: choose another agent`}
				title="Choose another agent"
				onClick={() => setOpen(!open)}
			>
				<AgentAvatar look={agent?.look} size={big ? 200 : 112} whole />
			</button>
			{open && (
				<div className="ff-picker-pop" role="dialog" aria-label="Choose your agent">
					<p className="ff-picker-title">Choose your agent</p>
					<div className="ff-picker-grid">
						{AGENT_FIGURES.map((f) => (
							<button
								key={f.id}
								type="button"
								className={`ff-picker-item ${f.id === current ? 'ff-picker-on' : ''}`}
								aria-pressed={f.id === current}
								disabled={!!busy}
								onClick={() => pick(f.id, f.name)}
								title={f.note}
							>
								<AgentAvatar look={{ kind: 'figure', id: f.id }} size={48} whole />
								<span data-no-translate>{busy === f.id ? '…' : f.name}</span>
							</button>
						))}
					</div>
					{error && <p className="ff-picker-error">{error}</p>}
					<Link
						href="/personalize#agent"
						className="ff-picker-more"
						onClick={() => setOpen(false)}
					>
						More agent settings →
					</Link>
				</div>
			)}
		</div>
	);
}
