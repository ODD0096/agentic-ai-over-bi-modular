'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useCallback, useRef, useState, useTransition, type FormEvent } from 'react';
import { Icon, IconName } from '@/common/icons';
import type { Catalog } from '@/components/packs/tiles';
import { Dictation } from '@/components/voice/Dictation';
import { getJson } from '@/core/services/browser/packActions';
import { workApi } from '@/core/services/browser/work';
import { resolveNavigation, type JarvisResult, type PersonalDashboard } from './navigation';
import styles from './jarvis.module.css';

const emptyCatalog: Catalog = {
	asof: '',
	periods: [],
	default_period: '',
	filters: [],
	dashboards: [],
};

export function JarvisGuide() {
	const router = useRouter();
	const pathname = usePathname();
	const trigger = useRef<HTMLButtonElement>(null);
	const input = useRef<HTMLInputElement>(null);
	const focusInput = useCallback((node: HTMLInputElement | null) => {
		input.current = node;
		node?.focus();
	}, []);
	const submitting = useRef(false);
	const [open, setOpen] = useState(false);
	const [request, setRequest] = useState('');
	const [attempt, setAttempt] = useState('');
	const [reading, setReading] = useState(false);
	const [navigating, startNavigation] = useTransition();
	const [result, setResult] = useState<JarvisResult | null>(null);
	const busy = reading || navigating;

	function close() {
		setOpen(false);
		trigger.current?.focus();
	}

	async function submit(event: FormEvent<HTMLFormElement>) {
		event.preventDefault();
		const command = request.trim();
		if (!command || submitting.current || navigating) return;
		const location = new URL(window.location.href);
		submitting.current = true;
		setReading(true);
		setAttempt(command);
		try {
			const [catalog, custom, workspaces] = await Promise.all([
				getJson<Catalog>('/api/packs/dashboards').catch(() => null),
				getJson<{ dashboards: PersonalDashboard[] }>('/api/packs/custom-dashboards').catch(
					() => null,
				),
				workApi.projects().catch(() => null),
			]);
			if (window.location.href !== location.href) {
				setResult({
					kind: 'clarify',
					message: 'The page changed while I was looking. Try the request again.',
				});
				return;
			}
			const next = resolveNavigation(
				command,
				catalog ?? emptyCatalog,
				custom?.dashboards ?? [],
				location,
				workspaces?.projects,
			);
			setResult(
				next.kind === 'clarify' && !catalog
					? {
							kind: 'clarify',
							message:
								'The dashboard catalog is unavailable. You can still open platform pages and workspaces.',
						}
					: next,
			);
			if (next.kind === 'open') {
				startNavigation(() => router.push(next.href));
				setRequest('');
			}
		} catch {
			setResult({
				kind: 'clarify',
				message: 'I couldn’t load your dashboard catalog. Try again in a moment.',
			});
		} finally {
			submitting.current = false;
			setReading(false);
		}
	}

	const chatHref =
		pathname === '/chat' || !attempt
			? '/chat'
			: '/chat?' + new URLSearchParams({ ask: attempt });

	return (
		<div
			className={styles.guide}
			onKeyDown={(event) => {
				if (event.key === 'Escape' && open) {
					event.stopPropagation();
					close();
				}
			}}
		>
			<button
				ref={trigger}
				type="button"
				aria-expanded={open}
				aria-controls={open ? 'jarvis-guide' : undefined}
				className={styles.launch}
				onClick={() => {
					if (open) close();
					else setOpen(true);
				}}
			>
				<span aria-hidden="true">✦</span> Jarvis
			</button>
			{open && (
				<section
					id="jarvis-guide"
					className={styles.panel}
					aria-label="Jarvis platform guide"
				>
					<form className={styles.form} onSubmit={submit}>
						<input
							ref={focusInput}
							value={request}
							onChange={(event) => setRequest(event.target.value)}
							aria-label="Ask Jarvis to open a view"
							placeholder="Open a view"
							maxLength={300}
							readOnly={busy}
						/>
						<Dictation
							onText={(text) => {
								if (!busy) setRequest(text.slice(0, 300));
								input.current?.focus();
							}}
						/>
						<button
							type="submit"
							className={styles.submit}
							disabled={busy || !request.trim()}
						>
							Show
						</button>
						<button
							type="button"
							className={styles.close}
							onClick={close}
							aria-label="Close Jarvis"
						>
							<Icon name={IconName.Close} className="size-4" />
						</button>
					</form>
					<div className={styles.feedback} role="status">
						{busy
							? 'Finding your view…'
							: result?.kind === 'open'
								? [result.title, ...result.scope].join(' · ')
								: result?.message}
					</div>
					{!busy && !result && (
						<div className={styles.examples}>
							{['Show all dashboards', 'Open Workspaces', 'Open Reports'].map(
								(example) => (
									<button
										type="button"
										key={example}
										onClick={() => {
											setRequest(example);
											input.current?.focus();
										}}
									>
										{example}
									</button>
								),
							)}
						</div>
					)}
					{!busy && result?.kind === 'clarify' && (
						<Link className={styles.chat} href={chatHref} onClick={close}>
							Ask Chief of Staff
						</Link>
					)}
				</section>
			)}
		</div>
	);
}
