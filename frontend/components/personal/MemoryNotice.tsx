'use client';

/* What the chat just learned about you (Memory, MEM-02/05): a quiet line above the composer.
   Saved memories can be undone; suggested ones (learn mode "suggest", or sensitive) wait for a yes. */

import Link from 'next/link';
import { useState } from 'react';
import { profileBrowserService } from '@core/services/browser/profile';


export type MemoryRow = { id: number; scope: 'personal' | 'business'; text: string; sensitive?: boolean };
export type Learned = { saved: MemoryRow[]; pending: MemoryRow[] };

export function MemoryNotice({ learned, onDone }: { learned: Learned; onDone: () => void }) {
	const [saved, setSaved] = useState(learned.saved);
	const [pending, setPending] = useState(learned.pending);
	const [busy, setBusy] = useState(false);

	const call = async (m: MemoryRow, init: RequestInit) => {
		setBusy(true);
		try {
			await profileBrowserService.changeMemory(m.scope, m.id, init);
		} finally {
			setBusy(false);
		}
	};
	const left = (s: MemoryRow[], p: MemoryRow[]) => {
		if (!s.length && !p.length) onDone();
	};

	if (!saved.length && !pending.length) return null;
	return (
		<div className="ff-memo" role="status" aria-live="polite">
			{saved.map((m) => (
				<p key={`s${m.id}`}>
					<span className="ff-memo-dot" aria-hidden />
					<span>
						<b>Remembered:</b> {m.text}
					</span>
					<button
						type="button"
						disabled={busy}
						onClick={async () => {
							await call(m, { method: 'DELETE' });
							const s = saved.filter((x) => x !== m);
							setSaved(s);
							left(s, pending);
						}}
					>
						Undo
					</button>
					<Link href="/personalize#memory">Manage</Link>
				</p>
			))}
			{pending.map((m) => (
				<p key={`p${m.id}`}>
					<span className="ff-memo-dot ff-memo-ask" aria-hidden />
					<span>
						<b>{m.sensitive ? 'Remember this personal detail?' : 'Remember this?'}</b> {m.text}
					</span>
					<button
						type="button"
						className="ff-memo-yes"
						disabled={busy}
						onClick={async () => {
							await call(m, { method: 'PATCH', body: JSON.stringify({ status: 'active' }) });
							const p = pending.filter((x) => x !== m);
							setPending(p);
							setSaved((s) => [...s, m]);
						}}
					>
						Save
					</button>
					<button
						type="button"
						disabled={busy}
						onClick={async () => {
							await call(m, { method: 'DELETE' });
							const p = pending.filter((x) => x !== m);
							setPending(p);
							left(saved, p);
						}}
					>
						Not now
					</button>
				</p>
			))}
			<button type="button" className="ff-memo-close" aria-label="Close" onClick={onDone}>
				×
			</button>
		</div>
	);
}
