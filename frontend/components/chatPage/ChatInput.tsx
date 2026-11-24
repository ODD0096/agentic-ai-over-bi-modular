// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { COMPOSE_EVENT } from '@/lib/chat/compose';
import { ModelPicker } from './ModelPicker';
import { VisualPicker } from './VisualPicker';
import { ToolChips, ToolPicker } from './ToolPicker';
import {
	useCallback,
	useEffect,
	useRef,
	useState,
	useSyncExternalStore,
	type KeyboardEvent,
	type FormEvent,
	type MouseEvent,
	type ComponentType,
} from 'react';
import { Button } from '@/common/Button';
import { Size, ButtonTheme } from '@/enums/button';
import { Icon, IconName } from '@/common/icons';
import { useTenant } from '@/lib/tenant/context';

const ADV_KEY = 'ff_chat_advanced';
const advListeners = new Set<() => void>();
const onAdvanced = (fn: () => void) => {
	advListeners.add(fn);
	return () => advListeners.delete(fn);
};
const readAdvanced = (): boolean => {
	try {
		return localStorage.getItem(ADV_KEY) === '1';
	} catch {
		return false; // storage blocked: stays closed
	}
};
const writeAdvanced = (v: boolean) => {
	try {
		localStorage.setItem(ADV_KEY, v ? '1' : '0');
	} catch {
		/* storage blocked: not remembered */
	}
	advListeners.forEach((fn) => fn());
};

type ChatInputProps = {
	/** Resolves false when the question was refused, so the text can be restored. */
	onSend: (text: string) => Promise<boolean>;
	onStop: () => void;
	isLoading: boolean;
	/** opens voice mode (talk with the agent); shown, as in ChatGPT, while the box is empty */
	onVoice?: () => void;
	/** a dictation button (speech to text into the box), when the browser can */
	Dictation?: ComponentType<{ onText: (text: string) => void }>;
};

export const ChatInput = ({ onSend, onStop, isLoading, onVoice, Dictation }: ChatInputProps) => {
	const tenant = useTenant();
	const textareaRef = useRef<HTMLTextAreaElement>(null);
	// Track whether the textarea currently has any non-whitespace text so the
	// Send button can be disabled/greyed-out when there's nothing to send.
	// We intentionally keep the textarea uncontrolled (perf + caret behaviour)
	// and only mirror the empty/non-empty flag into React state.
	const [hasText, setHasText] = useState(false);
	// the model, visuals and tools pickers are builder settings: behind "Advanced" (audit 20 Nov 2026), remembered here
	const advanced = useSyncExternalStore(onAdvanced, readAdvanced, () => false);
	const toggleAdvanced = () => writeAdvanced(!advanced);

	const resetHeight = () => {
		const el = textareaRef.current;
		if (!el) return;
		el.style.height = 'auto';
		el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
	};

	const handleInput = useCallback((e: FormEvent<HTMLTextAreaElement>) => {
		resetHeight();
		setHasText(e.currentTarget.value.trim().length > 0);
	}, []);

	const handleSubmit = useCallback(
		async (e?: FormEvent) => {
			e?.preventDefault();
			const el = textareaRef.current;
			if (!el) return;
			const text = el.value.trim();
			if (!text || isLoading) return;

			// Clear straight away so sending feels immediate, then put the text
			// back if the backend refused it — a rejected question is never added
			// to the transcript, so discarding it would lose it entirely.
			el.value = '';
			el.style.height = 'auto';
			setHasText(false);

			const accepted = await onSend(text);
			if (accepted) return;

			const target = textareaRef.current;
			if (!target || target.value.trim()) return;
			target.value = text;
			resetHeight();
			setHasText(true);
		},
		[onSend, isLoading],
	);

	// dictated text lands in the box, after what is there
	const insertText = useCallback((t: string) => {
		const el = textareaRef.current;
		if (!el) return;
		el.value = el.value ? `${el.value.replace(/\s+$/, '')} ${t}` : t;
		resetHeight();
		setHasText(el.value.trim().length > 0);
		el.focus();
	}, []);

	// a question from a chart's data point: it replaces what is in the box, ready to change or send
	useEffect(() => {
		const onCompose = (e: Event) => {
			const el = textareaRef.current;
			const q = (e as CustomEvent<string>).detail;
			if (!el || !q) return;
			el.value = q;
			resetHeight();
			setHasText(true);
			el.focus();
			el.setSelectionRange(q.length, q.length);
		};
		window.addEventListener(COMPOSE_EVENT, onCompose);
		return () => window.removeEventListener(COMPOSE_EVENT, onCompose);
	}, []);

	const handleKeyDown = useCallback(
		(e: KeyboardEvent<HTMLTextAreaElement>) => {
			if (e.key === 'Enter' && !e.shiftKey) {
				e.preventDefault();
				handleSubmit();
			}
		},
		[handleSubmit],
	);

	const handleStop = useCallback(
		(e: MouseEvent<HTMLButtonElement>) => {
			e.preventDefault();
			onStop();
		},
		[onStop],
	);

	return (
		<form onSubmit={handleSubmit} className="ff-chat-input bg-[var(--ff-bg)] px-4 pb-5 pt-3">
			{/* two rows, as ChatGPT and Claude: what you type on top, the model on the left and the actions on the right below */}
			<div className="ff-chat-inputbox mx-auto flex max-w-3xl flex-col">
				<textarea
					ref={textareaRef}
					rows={1}
					placeholder={tenant?.input_placeholder ?? 'Ask about your data…'}
					onInput={handleInput}
					onKeyDown={handleKeyDown}
					className="w-full resize-none bg-transparent px-2 py-2.5 text-[15px] text-[var(--ff-fg)] outline-none placeholder:text-[var(--ff-fg-muted)]"
				/>

				<ToolChips />
				<div className="ff-compose-tools">
					<span className="inline-flex">
						<button
							type="button"
							onClick={toggleAdvanced}
							aria-expanded={advanced}
							className="rounded-full px-2.5 py-1 text-xs text-[var(--ff-fg-muted)] transition hover:bg-[var(--ff-surface-3)] hover:text-[var(--ff-fg)] active:scale-[0.97]"
							title="Model, visuals and tools for the next question"
						>
							Advanced {advanced ? '‹' : '›'}
						</button>
					</span>
					{advanced && (
						<>
							<ModelPicker />
							<VisualPicker />
							<ToolPicker />
						</>
					)}
					<span className="flex-1" />
					{Dictation && <Dictation onText={insertText} />}
					{!isLoading && !hasText && onVoice ? (
						<button
							key="voice"
							type="button"
							className="ff-voice-btn"
							onClick={onVoice}
							aria-label="Talk with your agent"
							title="Talk with your agent"
						>
							<svg
								viewBox="0 0 24 24"
								width="18"
								height="18"
								fill="none"
								stroke="currentColor"
								strokeWidth="2"
								strokeLinecap="round"
								aria-hidden
							>
								<path d="M4 10v4M8 7v10M12 4v16M16 7v10M20 10v4" />
							</svg>
						</button>
					) : isLoading ? (
						<Button
							key="stop"
							theme={ButtonTheme.Danger}
							size={Size.LARGE}
							iconOnly
							type="button"
							onClick={handleStop}
							aria-label="Stop generation"
						>
							<Icon name={IconName.Stop} className="h-4 w-4" />
						</Button>
					) : (
						<Button
							key="send"
							theme={ButtonTheme.Primary}
							size={Size.LARGE}
							iconOnly
							type="submit"
							disabled={!hasText}
							aria-label="Send message"
						>
							<Icon name={IconName.Send} className="h-4 w-4" />
						</Button>
					)}
				</div>
			</div>
			{/* what the chat can and cannot do, in one line (audit 20 Nov 2026) */}
			<p className="mx-auto mt-2 max-w-3xl px-4 text-center text-[11.5px] leading-snug text-[var(--ff-fg-muted)]">
				Answers come from your organisation&apos;s governed data and cite their evidence.
				Agents read and propose; you decide. Answers can be wrong: check the evidence, and
				flag a wrong answer.
			</p>
		</form>
	);
};
