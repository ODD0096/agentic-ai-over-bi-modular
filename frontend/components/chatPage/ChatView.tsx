// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Spinner } from '@nvidia/foundations-react-core';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useChat } from '@lib/useChat';
import type { Conversation } from '@/types/chat';
import {
	conversationService,
	toConversation,
	type ConversationSummary,
	type ConversationDetail,
} from '@core/services/conversations';
import { semanticCompilationService } from '@core/services/settings';
import { ChatSidebar } from './ChatSidebar';
import { MessageList } from './MessageList';
import { AgentWorkspace } from './AgentWorkspace';
import { ChatInput } from './ChatInput';
import { ChatSuggestions } from './ChatSuggestions';
import { hasArabic } from '@lib/i18n/lang';
import { SemanticNotReady } from './SemanticNotReady';
import { MemoryNotice, type Learned } from '@components/personal/MemoryNotice';
import { CanvasProvider, CanvasToggle } from '@components/canvas/CanvasContext';
import dynamic from 'next/dynamic';

// the canvas editor (Tiptap and its extensions) is the heaviest part of the chat: loaded when the panel opens
const CanvasPanel = dynamic(
	() => import('@components/canvas/CanvasPanel').then((m) => m.CanvasPanel),
	{
		ssr: false,
	},
);
import { VoiceMode } from '@components/voice/VoiceMode';
import { primeVoiceAudio } from '@lib/voice/realtime/audio';
import { Dictation } from '@components/voice/Dictation';

// v2 (product owner, 19 Nov 2026): the history starts closed; a person's choice to open it is remembered
const HISTORY_KEY = 'ecl.chat.history.v2';
// the conversation open when the person left the chat, and when: back within five minutes, it opens again
const LAST_KEY = 'ff.chat.last';
const RESUME_MS = 5 * 60 * 1000;
const rememberLast = (id: string | null) => {
	try {
		if (id) localStorage.setItem(LAST_KEY, JSON.stringify({ id, at: Date.now() }));
		else localStorage.removeItem(LAST_KEY);
	} catch {
		/* not remembered */
	}
};
const recentLast = (): string | null => {
	try {
		const v = JSON.parse(localStorage.getItem(LAST_KEY) ?? 'null') as {
			id?: string;
			at?: number;
		} | null;
		return v?.id && v.at && Date.now() - v.at < RESUME_MS ? v.id : null;
	} catch {
		return null;
	}
};

export const ChatView = () => {
	const router = useRouter();
	const pathname = usePathname();
	const searchParams = useSearchParams();
	const rawFocus = searchParams.get('focus');
	const focusId = rawFocus != null && rawFocus.trim() !== '' ? rawFocus.trim() : null;

	const [activeConvId, setActiveConvId] = useState<string | null>(focusId);
	const [sidebarOpen, setSidebarOpen] = useState(false);
	// the chat history is closed by default (the History button opens it); remembered per browser
	const [historyHidden, setHistoryHidden] = useState(true);
	useEffect(() => {
		try {
			setHistoryHidden(localStorage.getItem(HISTORY_KEY) !== 'shown');
		} catch {
			/* closed by default */
		}
	}, []);
	const toggleHistory = useCallback(() => {
		setHistoryHidden((h) => {
			try {
				localStorage.setItem(HISTORY_KEY, h ? 'shown' : 'hidden');
			} catch {
				/* not remembered */
			}
			return !h;
		});
	}, []);
	const [conversations, setConversations] = useState<Conversation[]>([]);
	const [sidebarLoading, setSidebarLoading] = useState(true);
	const [messageListLoading, setMessageListLoading] = useState<boolean>(focusId != null);
	// null = still checking; false = semantic layer missing (block the chat area).
	const [semanticReady, setSemanticReady] = useState<boolean | null>(null);
	const loadedFocusRef = useRef<string | null>(null);

	const {
		messages,
		setMessages,
		steps,
		team,
		liveSql,
		isLoading,
		sendMessage,
		replyToSidekick,
		resumeIfRunning,
		stopGeneration,
		clearConversation,
	} = useChat();

	// The AI workspace (product owner, 19 Nov 2026): the team at work now; else the team of the answer whose
	// "Agent tree" toggle was pressed; else the team of the latest answer. Closing it keeps it closed until the
	// next run or the next toggle.
	const [workspaceOpen, setWorkspaceOpen] = useState(false);
	const [teamMsgId, setTeamMsgId] = useState<string | null>(null);
	const [workspaceClosed, setWorkspaceClosed] = useState(false);
	const liveTeam = isLoading && team.length > 0;
	useEffect(() => {
		if (!liveTeam) return;
		setTeamMsgId(null);
		setWorkspaceClosed(false);
	}, [liveTeam]);
	const latestTeamMsgId = useMemo(() => {
		for (let i = messages.length - 1; i >= 0; i -= 1) {
			const m = messages[i];
			if (m.role === 'user') break;
			if (m.sidekick?.team?.length) return m.id;
		}
		return null;
	}, [messages]);
	const shownTeamMsgId = liveTeam || workspaceClosed ? null : (teamMsgId ?? latestTeamMsgId);
	const shownTeamMsg = useMemo(
		() => messages.find((m) => m.id === shownTeamMsgId),
		[messages, shownTeamMsgId],
	);
	const workspaceTeam = useMemo(() => {
		if (workspaceClosed) return [];
		if (liveTeam) return team;
		return shownTeamMsg?.sidekick?.team ?? [];
	}, [liveTeam, team, workspaceClosed, shownTeamMsg]);
	// closed, there is still a team to show again: the one at work, else the latest answer's (owner, 19 Nov 2026:
	// close the workspace and open it whenever I want)
	const reopenCount = workspaceClosed
		? liveTeam
			? team.length
			: (messages.find((m) => m.id === latestTeamMsgId)?.sidekick?.team?.length ?? 0)
		: 0;
	const toggleTeam = useCallback(
		(msgId: string) => {
			if (shownTeamMsgId === msgId) {
				setWorkspaceClosed(true);
				setWorkspaceOpen(false);
				return;
			}
			setTeamMsgId(msgId);
			setWorkspaceClosed(false);
			setWorkspaceOpen(true);
		},
		[shownTeamMsgId],
	);

	const updateFocusInUrl = useCallback(
		(id: string | null) => {
			const params = new URLSearchParams(searchParams.toString());
			params.delete('ask'); // a follow-up from a dashboard is asked once, never again on reload
			if (id) {
				params.set('focus', id);
			} else {
				params.delete('focus');
			}
			const query = params.toString();
			router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
		},
		[router, pathname, searchParams],
	);

	const refreshConversations = useCallback(async () => {
		try {
			const summaries = await conversationService.list();
			setConversations(
				summaries.map((s: ConversationSummary) => ({
					id: s.id,
					title: s.title || 'New conversation',
					messages: [],
					createdAt: new Date(s.created_at).getTime(),
				})),
			);
		} catch {
			// ignore fetch errors
		}
	}, []);

	useEffect(() => {
		setSidebarLoading(true);
		refreshConversations().finally(() => setSidebarLoading(false));

		// A failed status call (e.g. the API restarting) is not "not built": retry a few times, then let the chat
		// try — the server still refuses a question without a semantic layer (409).
		let cancelled = false;
		const check = (attempt: number) =>
			semanticCompilationService
				.getStatus()
				.then((res) => !cancelled && setSemanticReady(res.calculated))
				.catch(() => {
					if (cancelled) return;
					if (attempt < 4)
						setTimeout(() => void check(attempt + 1), 2000 * (attempt + 1));
					else setSemanticReady(true);
				});
		void check(0);
		return () => {
			cancelled = true;
		};
	}, [refreshConversations]);

	useEffect(() => {
		if (!focusId) {
			loadedFocusRef.current = null;
			setMessageListLoading(false);
			return;
		}
		if (loadedFocusRef.current === focusId) return;
		loadedFocusRef.current = focusId;
		clearConversation();

		let active = true;
		setMessageListLoading(true);
		conversationService
			.get(focusId)
			.then((detail: ConversationDetail) => {
				if (!active) return;
				const conv = toConversation(detail);
				setActiveConvId(detail.id);
				setMessages(conv.messages);
				resumeIfRunning(detail.id);
			})
			.catch(() => {
				if (!active) return;
				loadedFocusRef.current = null;
				updateFocusInUrl(null);
			})
			.finally(() => {
				if (active) setMessageListLoading(false);
			});
		return () => {
			active = false;
		};
	}, [focusId, setMessages, resumeIfRunning, clearConversation, updateFocusInUrl]);

	// back on the chat without a conversation in the URL: reopen the one left less than five minutes ago
	const resumedRef = useRef(false);
	useEffect(() => {
		if (resumedRef.current) return;
		resumedRef.current = true;
		if (focusId || searchParams.get('ask')) return;
		const last = recentLast();
		if (last) updateFocusInUrl(last);
	}, [focusId, searchParams, updateFocusInUrl]);
	// the open conversation is remembered with the time; leaving the chat (another page, another tab) stamps it again
	const openRef = useRef<string | null>(activeConvId);
	useEffect(() => {
		openRef.current = activeConvId;
		if (activeConvId) rememberLast(activeConvId);
	}, [activeConvId]);
	useEffect(() => {
		const away = () =>
			document.visibilityState === 'hidden' &&
			openRef.current &&
			rememberLast(openRef.current);
		document.addEventListener('visibilitychange', away);
		return () => {
			document.removeEventListener('visibilitychange', away);
			if (openRef.current) rememberLast(openRef.current);
		};
	}, []);

	const handleNewChat = useCallback(async () => {
		rememberLast(null);
		clearConversation();
		setActiveConvId(null);
		setSidebarOpen(false);
		loadedFocusRef.current = null;
		updateFocusInUrl(null);
		await refreshConversations();
	}, [clearConversation, refreshConversations, updateFocusInUrl]);

	const handleSelectConversation = useCallback(
		async (id: string) => {
			if (id === activeConvId) {
				setSidebarOpen(false);
				updateFocusInUrl(id);
				return;
			}

			clearConversation();
			setMessageListLoading(true);
			try {
				const detail: ConversationDetail = await conversationService.get(id);
				const conv = toConversation(detail);
				loadedFocusRef.current = id;
				setActiveConvId(id);
				setMessages(conv.messages);
				resumeIfRunning(id);
				setSidebarOpen(false);
				updateFocusInUrl(id);
			} catch {
				// ignore fetch errors
			} finally {
				setMessageListLoading(false);
			}
		},
		[activeConvId, setMessages, resumeIfRunning, clearConversation, updateFocusInUrl],
	);

	const handleRename = useCallback(
		async (id: string, title: string) => {
			try {
				await conversationService.rename(id, title);
				await refreshConversations();
			} catch {
				// ignore
			}
		},
		[refreshConversations],
	);

	const handleDelete = useCallback(
		async (id: string) => {
			try {
				await conversationService.delete(id);
				if (activeConvId === id) {
					clearConversation();
					setActiveConvId(null);
					loadedFocusRef.current = null;
					updateFocusInUrl(null);
				}
				await refreshConversations();
			} catch {
				// ignore
			}
		},
		[activeConvId, clearConversation, refreshConversations, updateFocusInUrl],
	);

	// Memory: what the agent learned from the last message (saved, or waiting for a yes)
	const [learned, setLearned] = useState<Learned | null>(null);
	// voice mode: talk with the agent (it speaks its answers, with lip-sync)
	const [voiceOpen, setVoiceOpen] = useState(false);

	const handleSend = useCallback(
		async (input: string): Promise<boolean> => {
			// learn lasting preferences from the person's own words, beside the answer (never blocks it)
			void fetch('/api/me/learn', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ text: input }),
			})
				.then((r) => (r.ok ? (r.json() as Promise<Learned>) : null))
				.then((l) => {
					if (l && (l.saved.length || l.pending.length)) setLearned(l);
				})
				.catch(() => undefined);
			// The agent's retrieval index is English: an Arabic question is sent in English, and the
			// conversation still shows the person's own words (the pair is stored for the Arabic layer).
			let text = input;
			if (hasArabic(input)) {
				try {
					const res = await fetch('/api/i18n/to-english', {
						method: 'POST',
						headers: { 'Content-Type': 'application/json' },
						body: JSON.stringify({ text: input }),
					});
					if (res.ok) text = ((await res.json()) as { english: string }).english || input;
				} catch {
					/* send as typed */
				}
			}
			let convId = activeConvId;
			if (!convId) {
				try {
					const title = text.slice(0, 50) || 'New conversation';
					const created = await conversationService.create(title);
					convId = created.id;
					loadedFocusRef.current = convId;
					setActiveConvId(convId);
					updateFocusInUrl(convId);
					refreshConversations();
				} catch {
					return false;
				}
			}
			return sendMessage(text, convId);
		},
		[activeConvId, sendMessage, refreshConversations, updateFocusInUrl],
	);

	// A follow-up from a click in a dashboard (/chat?ask=…): start a new conversation with it, once.
	const askedRef = useRef(false);
	useEffect(() => {
		const ask = searchParams.get('ask');
		if (!ask || askedRef.current || !semanticReady) return;
		askedRef.current = true;
		clearConversation();
		setActiveConvId(null);
		const params = new URLSearchParams(searchParams.toString());
		params.delete('ask');
		router.replace(params.toString() ? `${pathname}?${params}` : pathname, { scroll: false });
		void handleSend(ask);
	}, [searchParams, semanticReady, handleSend, clearConversation, router, pathname]);

	return (
		<CanvasProvider messages={messages} isLoading={isLoading} conversationId={activeConvId}>
			<div className="ff-chat flex h-full bg-[var(--ff-bg)]">
				<ChatSidebar
					collapsed={historyHidden}
					onCollapse={toggleHistory}
					conversations={conversations}
					activeId={activeConvId}
					onSelect={handleSelectConversation}
					onNewChat={handleNewChat}
					onRename={handleRename}
					onDelete={handleDelete}
					isOpen={sidebarOpen}
					onToggle={() => setSidebarOpen((o) => !o)}
					sidebarLoading={sidebarLoading}
				/>

				<main className="flex min-w-0 flex-1 flex-col">
					<div className="ff-chat-tools flex h-11 shrink-0 items-center gap-2 px-3">
						{historyHidden && (
							<button
								type="button"
								onClick={toggleHistory}
								className="ff-history-btn"
								aria-label="Show chat history"
								title="Chat history"
							>
								<svg
									viewBox="0 0 20 20"
									width="15"
									height="15"
									fill="none"
									stroke="currentColor"
									strokeWidth="1.6"
									strokeLinecap="round"
									aria-hidden
								>
									<path d="M3.5 10a6.5 6.5 0 1 0 1.9-4.6M3.5 3.5v3h3M10 6.5V10l2.5 1.5" />
								</svg>
								History
							</button>
						)}
						<span className="ms-auto" />
						<CanvasToggle />
					</div>
					{semanticReady == null ? (
						<div className="flex flex-1 items-center justify-center">
							<Spinner aria-label="Checking semantic layer" className="h-10 w-10" />
						</div>
					) : !semanticReady ? (
						<SemanticNotReady />
					) : (
						<>
							{/* no "Noticed in your figures" above a conversation (owner, 19 Nov 2026): the empty chat shows those
							    movements in its own cards; ProactivePrompts stays available */}
							<MessageList
								messages={messages}
								isLoading={isLoading}
								steps={steps}
								liveSql={liveSql}
								messageListLoading={messageListLoading}
								onPick={(q) => {
									void handleSend(q);
								}}
								onSidekickReply={(threadId, reply, said) =>
									replyToSidekick(threadId, reply, said, activeConvId)
								}
								shownTeamMsgId={shownTeamMsgId}
								onToggleTeam={toggleTeam}
								footer={
									<ChatSuggestions
										messages={messages}
										isLoading={isLoading}
										onPick={(q) => {
											void handleSend(q);
										}}
									/>
								}
							/>

							{learned && (
								<MemoryNotice
									key={learned.saved
										.concat(learned.pending)
										.map((m) => m.id)
										.join('-')}
									learned={learned}
									onDone={() => setLearned(null)}
								/>
							)}

							<ChatInput
								onSend={handleSend}
								onStop={stopGeneration}
								isLoading={isLoading}
								onVoice={() => {
									primeVoiceAudio(); // in the click: the browser lets the call's audio start
									setVoiceOpen(true);
								}}
								Dictation={Dictation}
							/>
							<VoiceMode
								open={voiceOpen}
								onClose={() => setVoiceOpen(false)}
								send={async (t) => {
									await handleSend(t);
								}}
								messages={messages}
								isLoading={isLoading}
								conversationId={async () => {
									// a realtime call answers in this conversation; a new chat gets one first
									if (activeConvId) return activeConvId;
									const c = await conversationService.create('Voice call');
									// no URL change here: it would remount the chat (Suspense) and close the call
									setActiveConvId(c.id);
									loadedFocusRef.current = c.id;
									return c.id;
								}}
								onRealtimeAnswer={() => {
									const id = openRef.current;
									if (!id) return;
									void conversationService
										.get(id)
										.then((d: ConversationDetail) => {
											if (openRef.current === id)
												setMessages(toConversation(d).messages);
										})
										.catch(() => undefined);
								}}
							/>
						</>
					)}
				</main>

				{reopenCount > 0 && (
					<button
						type="button"
						onClick={() => (setWorkspaceClosed(false), setWorkspaceOpen(true))}
						aria-label="Open the AI workspace"
						className="fixed right-5 top-[5.4rem] z-30 hidden rounded-full border border-[var(--ff-border-subtle)] bg-[var(--ff-surface)] px-3 py-1.5 text-xs shadow transition hover:-translate-y-0.5 lg:block"
					>
						AI workspace · {reopenCount} agents
					</button>
				)}
				{workspaceTeam.length > 0 && (
					<>
						<div className="hidden w-[52%] max-w-[60rem] min-w-[26rem] lg:flex lg:flex-col">
							<AgentWorkspace
								key={shownTeamMsgId ?? 'live'}
								team={workspaceTeam}
								live={liveTeam}
								info={liveTeam ? undefined : shownTeamMsg?.sidekick}
								messageId={
									liveTeam
										? null
										: (shownTeamMsg?.sidekick?.message_id ??
											(shownTeamMsg?.live ? null : shownTeamMsg?.id))
								}
								onClose={() => setWorkspaceClosed(true)}
							/>
						</div>
						{!workspaceOpen && (
							<button
								type="button"
								onClick={() => setWorkspaceOpen(true)}
								className="fixed left-4 top-[5.4rem] z-30 rounded-full border border-[var(--ff-accent-border)] bg-[var(--ff-surface)] px-3 py-1.5 text-xs shadow lg:hidden"
							>
								AI workspace · {workspaceTeam.length} agents
							</button>
						)}
						{workspaceOpen && (
							// on the phone the sheet covers the chat: the page's own ground (globals.css, body:has(.ff-topbar-glass)),
							// since the glass look makes every surface token see-through
							<div className="fixed inset-0 z-[80] flex flex-col bg-[#e3e3e6] lg:hidden dark:bg-[#0d0e10]">
								<AgentWorkspace
									key={shownTeamMsgId ?? 'live'}
									team={workspaceTeam}
									live={liveTeam}
									info={liveTeam ? undefined : shownTeamMsg?.sidekick}
									messageId={
										liveTeam
											? null
											: (shownTeamMsg?.sidekick?.message_id ??
												(shownTeamMsg?.live ? null : shownTeamMsg?.id))
									}
									onClose={() => setWorkspaceOpen(false)}
								/>
							</div>
						)}
					</>
				)}

				<CanvasPanel />
			</div>
		</CanvasProvider>
	);
};
