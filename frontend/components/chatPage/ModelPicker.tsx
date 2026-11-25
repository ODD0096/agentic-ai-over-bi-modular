'use client';

/* The model and reasoning for the next question, chosen in the chat box: a small pill opens the models — Claude
   (through the Claude CLI) and GPT (through the Codex CLI, with the owner's ChatGPT login; three shown, the rest under
   "More models"). Hovering a model (or pressing → on it) opens its reasoning levels to the right, level with that
   model: the model's default marked Recommended, the heavy levels marked as slower and using more. Clicking a model
   keeps the current level when it has it. The menu opens right above the pill (at the left of the chat box), so its
   side menus fit to the right; crossing to them never closes them. Kept in this browser (lib/chat/modelPick.ts). */

import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { CLAUDE_MODELS, setPick, usePick, type ModelOption } from '@lib/chat/modelPick';
import { chatBrowserService } from '@core/services/browser/chatBrowser';


const EFFORT: Record<string, string> = { low: 'Low', medium: 'Medium', high: 'High', xhigh: 'Extra', max: 'Max', ultra: 'Ultra' };
const HEAVY = new Set(['max', 'ultra']);
/** The GPT models shown at once; the rest are under More models. */
const PRIMARY_GPT = ['gpt-6.1-sol', 'gpt-6-luna', 'gpt-5.6-luna'];
const LIST_W = 270;
const SUB_W = 280;
const GAP = 8;
const short = (label: string) => label.replace(/^Claude /, '');
const keyOf = (m: ModelOption) => `${m.engine}:${m.id}`;

let listCache: ModelOption[] | null = null;

type Sub = { model: ModelOption; top: number; inMore: boolean } | null;

export function ModelPicker() {
	const pick = usePick();
	const [open, setOpen] = useState(false);
	const [models, setModels] = useState<ModelOption[]>(listCache ?? CLAUDE_MODELS);
	const [sub, setSub] = useState<Sub>(null);
	const [more, setMore] = useState<{ top: number } | null>(null);
	const [shift, setShift] = useState(0);
	// on a narrow screen the side menus open over the list, a little to the right, instead of beside it
	const [narrow, setNarrow] = useState(false);
	// room for a second side menu (reasoning beside More models); without it reasoning opens over More models
	const [wide, setWide] = useState(true);
	const box = useRef<HTMLDivElement>(null);
	const pop = useRef<HTMLDivElement>(null);
	const list = useRef<HTMLDivElement>(null);
	const morePanel = useRef<HTMLDivElement>(null);
	const subPanel = useRef<HTMLDivElement>(null);
	// crossing from the list to a side menu must not close it: closing waits a moment, re-entering cancels it
	const closing = useRef<ReturnType<typeof setTimeout> | null>(null);
	const keep = () => {
		if (closing.current) clearTimeout(closing.current);
		closing.current = null;
	};
	// moving diagonally to an open side menu crosses other rows: a hover switches the menu only after a short
	// pause, and reaching the side menu cancels the switch
	const switching = useRef<ReturnType<typeof setTimeout> | null>(null);
	const hold = () => {
		if (switching.current) clearTimeout(switching.current);
		switching.current = null;
	};
	const hoverTo = (apply: () => void) => {
		hold();
		if (!sub && !more) return apply();
		switching.current = setTimeout(apply, 160);
	};
	const leave = () => {
		keep();
		hold();
		closing.current = setTimeout(() => {
			setSub(null);
			setMore(null);
		}, 300);
	};

	useEffect(() => {
		if (!open || listCache) return;
		let alive = true;
		chatBrowserService.listModels()
			.then((r) => (r.ok ? (r.json() as Promise<{ models: ModelOption[] }>) : null))
			.then((d) => {
				if (!alive || !d?.models?.length) return;
				listCache = d.models;
				setModels(d.models);
			})
			.catch(() => undefined);
		return () => {
			alive = false;
		};
	}, [open]);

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

	// keep a side menu on the screen: level with its model, lifted when it would run past the bottom
	useLayoutEffect(() => {
		for (const el of [morePanel.current, subPanel.current]) {
			if (!el) continue;
			el.style.transform = ''; // measure where it would sit, then lift it by what runs past the bottom
			const over = el.getBoundingClientRect().bottom - (window.innerHeight - 8);
			if (over > 0) el.style.transform = `translateY(${-over}px)`;
		}
	}, [sub, more]);

	const isOn = (m: ModelOption) => (pick ? pick.engine === m.engine && pick.model === m.id : m.engine === 'claude' && m.id === 'sonnet');
	const effortOf = (m: ModelOption) => (isOn(m) ? (pick?.effort ?? 'medium') : null);
	const label = pick ? `${short(pick.label)} · ${EFFORT[pick.effort] ?? pick.effort}` : 'Sonnet 5.5 · Medium';
	const choose = (m: ModelOption, effort?: string) => {
		const e = effort ?? (pick && m.efforts.includes(pick.effort) ? pick.effort : m.default || m.efforts[0] || 'medium');
		setPick({ engine: m.engine, model: m.id, label: m.label, effort: e });
	};
	const claude = models.filter((m) => m.engine === 'claude');
	const gpt = models.filter((m) => m.engine === 'codex');
	const gptShown = gpt.filter((m) => PRIMARY_GPT.includes(m.id));
	const gptMore = gpt.filter((m) => !PRIMARY_GPT.includes(m.id));
	const pickedInMore = gptMore.some(isOn);

	/** Where a row sits in the menu, so a side menu opens level with it. */
	const rowTop = (el: HTMLElement, panel: HTMLElement | null, base = 0) => base + el.offsetTop - (panel?.scrollTop ?? 0);

	const modelRow = (m: ModelOption, inMore: boolean) => {
		const on = isOn(m);
		const open1 = sub?.model && keyOf(sub.model) === keyOf(m);
		return (
			<button
				key={keyOf(m)}
				type="button"
				role="radio"
				aria-checked={on}
				className={`ff-model-item ${on ? 'ff-model-on' : ''} ${open1 ? 'ff-model-hover' : ''}`}
				onMouseEnter={(e) => {
					const top = rowTop(e.currentTarget, inMore ? morePanel.current : list.current, inMore ? (more?.top ?? 0) : 0);
					hoverTo(() => {
						if (!inMore) setMore(null);
						setSub({ model: m, inMore, top });
					});
				}}
				onMouseLeave={hold}
				onFocus={(e) => setSub({ model: m, inMore, top: rowTop(e.currentTarget, inMore ? morePanel.current : list.current, inMore ? (more?.top ?? 0) : 0) })}
				onKeyDown={(e) => {
					if (e.key === 'ArrowRight') {
						e.preventDefault();
						requestAnimationFrame(() => (subPanel.current?.querySelector('button') as HTMLButtonElement | null)?.focus());
					}
				}}
				onClick={() => choose(m)}
			>
				<span>{m.label}</span>
				<span className="ff-model-right">
					{on && <em>{EFFORT[effortOf(m) ?? ''] ?? ''}</em>}
					<svg viewBox="0 0 12 12" width="10" height="10" aria-hidden>
						<path d="M4.5 3 7.5 6 4.5 9" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
					</svg>
				</span>
			</button>
		);
	};

	return (
		<div className="ff-model" ref={box}>
			<button
				type="button"
				className="ff-model-pill"
				aria-haspopup="dialog"
				aria-expanded={open}
				onClick={() => {
					// room on the right for the side menus (two when More models is open): shift the menu left where
					// the screen ends; on a narrow screen they open over the list instead
					if (!open && box.current) {
						// the menu opens right above the pill; the side menus open to its right when they fit, else over it
						const left = box.current.getBoundingClientRect().left;
						const room = window.innerWidth - left;
						setNarrow(room < LIST_W + GAP + SUB_W + 16);
						setWide(room >= LIST_W + 2 * (GAP + SUB_W) + 16);
						setShift(Math.min(0, window.innerWidth - left - LIST_W - 16));
					}
					setOpen(!open);
					setSub(null);
					setMore(null);
				}}
				title="Model and reasoning for your next question"
			>
				{label}
				<svg viewBox="0 0 12 12" width="10" height="10" aria-hidden>
					<path d="M3 4.5 6 7.5 9 4.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
				</svg>
			</button>
			{open && (
				<div
					ref={pop}
					className="ff-model-pop"
					role="dialog"
					aria-label="Model and reasoning"
					style={{ left: shift }}
					onMouseEnter={keep}
					onMouseLeave={leave}
				>
					<div className="ff-model-list" ref={list} style={{ width: LIST_W }}>
						<div className="ff-model-group" role="radiogroup" aria-label="Claude">
							<p>Claude</p>
							{claude.map((m) => modelRow(m, false))}
						</div>
						{gpt.length > 0 && (
							<div className="ff-model-group" role="radiogroup" aria-label="GPT · through Codex">
								<p>GPT · through Codex</p>
								{gptShown.map((m) => modelRow(m, false))}
								{gptMore.length > 0 && (
									<button
										type="button"
										className={`ff-model-item ${more ? 'ff-model-hover' : ''} ${pickedInMore ? 'ff-model-on' : ''}`}
										aria-haspopup="menu"
										aria-expanded={!!more}
										onMouseEnter={(e) => {
											const top = rowTop(e.currentTarget, list.current);
											hoverTo(() => {
												setSub(null);
												setMore({ top });
											});
										}}
										onMouseLeave={hold}
										onClick={(e) => {
											setSub(null);
											setMore(more ? null : { top: rowTop(e.currentTarget, list.current) });
										}}
									>
										<span>More models</span>
										<span className="ff-model-right">
											{pickedInMore && pick && <em>{short(pick.label)}</em>}
											<svg viewBox="0 0 12 12" width="10" height="10" aria-hidden>
												<path d="M4.5 3 7.5 6 4.5 9" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
											</svg>
										</span>
									</button>
								)}
							</div>
						)}
						{gpt.length === 0 && <p className="ff-model-note">GPT models appear when Codex is installed on this Mac.</p>}
						{pick && (
							<button type="button" className="ff-model-reset" onClick={() => setPick(null)}>
								Back to the default (Sonnet 5.5, Medium)
							</button>
						)}
					</div>
					{more && (
						<div
							ref={morePanel}
							className="ff-model-side"
							role="radiogroup"
							aria-label="More GPT models"
							onMouseEnter={hold}
							style={narrow ? { top: more.top, left: 24, width: LIST_W - 24 } : { top: more.top, left: LIST_W + GAP, width: SUB_W }}
						>
							{gptMore.map((m) => modelRow(m, true))}
						</div>
					)}
					{sub && (
						<div
							ref={subPanel}
							className="ff-model-side"
							role="menu"
							aria-label={`Reasoning for ${sub.model.label}`}
							onMouseEnter={hold}
							style={
								narrow
									? { top: sub.top, left: sub.inMore ? 48 : 24, width: LIST_W - (sub.inMore ? 48 : 24) }
									: sub.inMore && !wide
										? { top: sub.top, left: LIST_W + GAP + 24, width: SUB_W - 24 }
										: { top: sub.top, left: sub.inMore ? LIST_W + GAP + SUB_W + GAP : LIST_W + GAP, width: SUB_W }
							}
						>
							<p className="ff-model-sub-note">Higher reasoning means more thorough answers, but takes longer and uses more.</p>
							{sub.model.efforts.map((e) => {
								const on = effortOf(sub.model) === e;
								return (
									<button
										key={e}
										type="button"
										role="menuitemradio"
										aria-checked={on}
										className={on ? 'ff-model-level ff-model-level-on' : 'ff-model-level'}
										onKeyDown={(ev) => {
											if (ev.key === 'ArrowLeft') {
												ev.preventDefault();
												(pop.current?.querySelector('.ff-model-hover') as HTMLButtonElement | null)?.focus();
											}
										}}
										onClick={() => {
											choose(sub.model, e);
											setOpen(false);
										}}
									>
										<span>
											{EFFORT[e] ?? e}
											{e === sub.model.default && <i className="ff-model-tag">Recommended</i>}
											{HEAVY.has(e) && <i className="ff-model-warn">⚠ slower, uses more</i>}
										</span>
										{on && (
											<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden>
												<path d="M3.5 8.5 6.5 11.5 12.5 4.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
											</svg>
										)}
									</button>
								);
							})}
						</div>
					)}
				</div>
			)}
		</div>
	);
}
