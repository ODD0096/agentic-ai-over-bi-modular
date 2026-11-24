'use client';

/* "PowerPoint report": the dashboard as a deck for the current filters, in the interface's language.
   By default an AI agent makes it with SlidePoise (Personalization → Visuals: the agent and its image tool):
   it designs every slide and rebuilds it as editable PowerPoint, which takes a few minutes; the button shows how
   far it is, and the deck is offered only when every number in it is in the data. The quick template deck
   (built here from the same content) is the other choice, and the fallback when the agent cannot finish. */

import { useEffect, useRef, useState } from 'react';
import { uiLang } from '@/lib/i18n/lang';
import { usePersonal } from '@/lib/personal/usePersonal';

type Props = { region: string; product: string; period: 'mom' | 'qtd' | 'ytd' | string };
type State =
	| { kind: 'idle' }
	| { kind: 'running' }
	| { kind: 'ai'; id: number; progress: string }
	| { kind: 'ready'; id: number }
	| { kind: 'error'; message: string; ai?: boolean };
type Job = {
	id: number;
	status: 'starting' | 'writing' | 'designing' | 'ready' | 'failed' | 'refused';
	progress: string;
	error: string | null;
};
const KEY = 'ecl.aiDeck';

async function save(blob: Blob, name: string) {
	const href = URL.createObjectURL(blob);
	const a = document.createElement('a');
	a.href = href;
	a.download = name;
	document.body.appendChild(a);
	a.click();
	a.remove();
	setTimeout(() => URL.revokeObjectURL(href), 10_000);
}

const VIOLET = 'var(--ff-accent)';

const pill: React.CSSProperties = {
	display: 'inline-flex',
	alignItems: 'center',
	gap: 8,
	font: 'inherit',
	fontSize: '0.82rem',
	fontWeight: 600,
	lineHeight: 1.2,
	padding: '7px 15px',
	borderRadius: 999,
	border: `1px solid ${VIOLET}`,
	background: VIOLET,
	color: '#fff',
	cursor: 'pointer',
	whiteSpace: 'nowrap',
};

function Spinner({ still }: { still: boolean }) {
	return (
		<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden>
			<circle
				cx="7"
				cy="7"
				r="5.5"
				fill="none"
				stroke="rgba(255,255,255,0.35)"
				strokeWidth="2"
			/>
			<path
				d="M7 1.5a5.5 5.5 0 0 1 5.5 5.5"
				fill="none"
				stroke="var(--ff-lime)"
				strokeWidth="2"
				strokeLinecap="round"
			>
				{!still && (
					<animateTransform
						attributeName="transform"
						type="rotate"
						from="0 7 7"
						to="360 7 7"
						dur="0.8s"
						repeatCount="indefinite"
					/>
				)}
			</path>
		</svg>
	);
}

function DeckIcon() {
	return (
		<svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden>
			<rect
				x="1.5"
				y="2.5"
				width="13"
				height="9"
				rx="1.5"
				stroke="currentColor"
				strokeWidth="1.5"
			/>
			<path
				d="M8 11.5v2.5M5.5 14h5"
				stroke="currentColor"
				strokeWidth="1.5"
				strokeLinecap="round"
			/>
			<path
				d="M4.5 9V7.5M7 9V5.5M9.5 9V6.5"
				stroke="var(--ff-lime)"
				strokeWidth="1.5"
				strokeLinecap="round"
			/>
		</svg>
	);
}

export function ReportButton({ region, product, period }: Props) {
	const [state, setState] = useState<State>({ kind: 'idle' });
	const [still, setStill] = useState(false);
	const maker = usePersonal()?.settings.slide_maker ?? 'slidepoise';
	const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
	useEffect(
		() => () => {
			if (timer.current) clearTimeout(timer.current);
		},
		[],
	);

	const template = async () => {
		setState({ kind: 'running' });
		const qs = new URLSearchParams({ region, product, period, lang: uiLang() });
		try {
			const res = await fetch(`/api/report/pptx?${qs}`, { cache: 'no-store' });
			if (!res.ok) {
				const err = (await res.json().catch(() => ({}))) as { error?: string };
				throw new Error(err.error || `The report could not be made (${res.status}).`);
			}
			const name =
				/filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ??
				'ECL-report.pptx';
			await save(await res.blob(), name);
			setState({ kind: 'idle' });
		} catch (e) {
			setState({
				kind: 'error',
				message: e instanceof Error ? e.message : 'The report could not be made.',
			});
		}
	};

	const download = async (id: number) => {
		const res = await fetch(`/api/ecl-dashboard/report/ai-deck/${id}/file`, {
			cache: 'no-store',
		});
		if (!res.ok) throw new Error(`The deck could not be downloaded (${res.status}).`);
		await save(await res.blob(), `ECL-report-${id}.pptx`);
	};

	// follow the agent until the deck is ready (it keeps going on the server if you leave the page)
	const follow = (id: number) => {
		const tick = async () => {
			try {
				const j = (await (
					await fetch(`/api/ecl-dashboard/report/ai-deck/${id}`, { cache: 'no-store' })
				).json()) as Job;
				if (j.status === 'ready') {
					try {
						localStorage.removeItem(KEY);
					} catch {
						/* nothing to forget */
					}
					setState({ kind: 'ready', id });
					await download(id);
					return;
				}
				if (j.status === 'failed' || j.status === 'refused') {
					try {
						localStorage.removeItem(KEY);
					} catch {
						/* nothing to forget */
					}
					setState({
						kind: 'error',
						ai: true,
						message: j.error ?? 'The agent could not make the deck.',
					});
					return;
				}
				setState({ kind: 'ai', id, progress: j.progress || 'Starting the agent' });
			} catch {
				/* a missed poll; try again */
			}
			timer.current = setTimeout(tick, 5000);
		};
		void tick();
	};

	// a deck still being made from an earlier visit
	const resumed = useRef(false);
	useEffect(() => {
		if (resumed.current) return;
		resumed.current = true;
		try {
			const id = Number(localStorage.getItem(KEY));
			if (id > 0) follow(id);
		} catch {
			/* no earlier deck */
		}
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, []);

	const run = async () => {
		if (state.kind === 'running' || state.kind === 'ai') return;
		setStill(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false);
		if (maker !== 'slidepoise') return template();
		setState({ kind: 'ai', id: 0, progress: 'Starting the agent' });
		try {
			const res = await fetch('/api/ecl-dashboard/report/ai-deck', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ region, product, period, lang: uiLang() }),
			});
			if (!res.ok) throw new Error(`The agent could not start (${res.status}).`);
			const job = (await res.json()) as Job;
			try {
				localStorage.setItem(KEY, String(job.id));
			} catch {
				/* the page follows it while open */
			}
			follow(job.id);
		} catch (e) {
			setState({
				kind: 'error',
				ai: true,
				message: e instanceof Error ? e.message : 'The agent could not start.',
			});
		}
	};

	const running = state.kind === 'running' || state.kind === 'ai';
	return (
		<span style={{ display: 'inline-flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
			<button
				type="button"
				onClick={run}
				disabled={running}
				aria-busy={running}
				title="Download this dashboard as a PowerPoint report"
				style={{ ...pill, ...(running ? { cursor: 'progress', opacity: 0.92 } : null) }}
			>
				{running ? <Spinner still={still} /> : <DeckIcon />}
				<span>
					{state.kind === 'ai'
						? 'The AI is making the deck…'
						: running
							? 'Writing the report…'
							: 'PowerPoint report'}
				</span>
			</button>
			{state.kind === 'running' && (
				<span role="status" style={{ fontSize: '0.75rem', color: 'var(--ff-fg-muted)' }}>
					This can take a minute the first time.
				</span>
			)}
			{state.kind === 'ai' && (
				<span role="status" style={{ fontSize: '0.75rem', color: 'var(--ff-fg-muted)' }}>
					{state.progress}. A deck takes a few minutes; you can leave this page.
				</span>
			)}
			{state.kind === 'ready' && (
				<span role="status" style={{ fontSize: '0.75rem', color: 'var(--ff-ok-text)' }}>
					Ready: every number checked against the data.{' '}
					<button
						type="button"
						onClick={() => void download(state.id)}
						style={{
							font: 'inherit',
							fontWeight: 600,
							color: VIOLET,
							background: 'none',
							border: 0,
							padding: 0,
							cursor: 'pointer',
							textDecoration: 'underline',
						}}
					>
						Download again
					</button>
				</span>
			)}
			{state.kind === 'error' && (
				<span
					role="alert"
					style={{ fontSize: '0.78rem', color: 'var(--ff-bad-text)', maxWidth: 360 }}
				>
					{state.message}{' '}
					<button
						type="button"
						onClick={run}
						style={{
							font: 'inherit',
							fontWeight: 600,
							color: VIOLET,
							background: 'none',
							border: 0,
							padding: 0,
							cursor: 'pointer',
							textDecoration: 'underline',
						}}
					>
						Try again
					</button>
					{state.ai && (
						<>
							{' · '}
							<button
								type="button"
								onClick={() => void template()}
								style={{
									font: 'inherit',
									fontWeight: 600,
									color: VIOLET,
									background: 'none',
									border: 0,
									padding: 0,
									cursor: 'pointer',
									textDecoration: 'underline',
								}}
							>
								Quick template deck instead
							</button>
						</>
					)}
				</span>
			)}
		</span>
	);
}
