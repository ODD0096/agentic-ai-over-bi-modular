// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useSession } from '@/auth/auth-client';
import { userCan } from '@/auth/permissions';
import type { Conversation } from '@/types/chat';
import { Button, SelectButton } from '@/common/Button';
import { EmptyState } from '@/common/EmptyState';
import { Size, ButtonTheme, SelectButtonTheme } from '@/enums/button';
import { EmptyStateVariant } from '@/enums/emptyState';
import { formatDate } from '@/common/date';
import { Icon, IconName } from '@/common/icons';
import { SkeletonRows } from '@/common/Skeleton';
import { ConfirmModal } from '@/common/modal';
import { PopoverMenu, type PopoverMenuItem } from '@/common/PopoverMenu';
import { Text } from '@/common/Text';
import { useAppName } from '@/lib/tenant/context';

type ChatSidebarProps = {
	conversations: Conversation[];
	activeId: string | null;
	onSelect: (id: string) => void;
	onNewChat: () => void;
	onRename: (id: string, title: string) => void;
	onDelete: (id: string) => void;
	isOpen: boolean;
	onToggle: () => void;
	sidebarLoading?: boolean;
	/** Wide screens: the history is folded away (the chat shows a "History" button to bring it back). */
	collapsed?: boolean;
	onCollapse?: () => void;
};

function ConversationItem({
	conv,
	isActive,
	onSelect,
	onRename,
	onDelete,
	canDelete,
}: {
	conv: Conversation;
	isActive: boolean;
	onSelect: () => void;
	onRename: (title: string) => void;
	onDelete: () => void;
	canDelete: boolean;
}) {
	const [editing, setEditing] = useState(false);
	const [confirmDelete, setConfirmDelete] = useState(false);
	const [editValue, setEditValue] = useState(conv.title);
	const inputRef = useRef<HTMLInputElement>(null);

	useEffect(() => {
		if (editing) inputRef.current?.focus();
	}, [editing]);

	const handleRenameSubmit = useCallback(() => {
		const trimmed = editValue.trim();
		if (trimmed && trimmed !== conv.title) {
			onRename(trimmed);
		}
		setEditing(false);
	}, [editValue, conv.title, onRename]);

	if (editing) {
		return (
			<li>
				<form
					onSubmit={(e) => {
						e.preventDefault();
						handleRenameSubmit();
					}}
					className="flex gap-1 px-1 py-1"
				>
					<input
						ref={inputRef}
						value={editValue}
						onChange={(e) => setEditValue(e.target.value)}
						onBlur={handleRenameSubmit}
						onKeyDown={(e) => {
							if (e.key === 'Escape') {
								setEditValue(conv.title);
								setEditing(false);
							}
						}}
						className="min-w-0 flex-1 rounded border border-[var(--ff-border-strong)] bg-[var(--ff-input)] px-2 py-1 text-sm text-[var(--ff-fg)] outline-none focus:border-[var(--ff-accent)]"
					/>
				</form>
			</li>
		);
	}

	return (
		<li className="group relative">
			<SelectButton
				theme={SelectButtonTheme.ListItemTwoLine}
				selected={isActive}
				onClick={onSelect}
			>
				<Text text={conv.title} />
				<span className="mt-0.5 block text-[10px] text-secondary">
					{formatDate(conv.createdAt, '(DD.MM.YY)')}
				</span>
			</SelectButton>

			<PopoverMenu
				className="absolute right-1 top-1.5 opacity-0 transition-opacity group-hover:opacity-100"
				items={[
					{
						label: 'Rename',
						icon: <Icon name={IconName.Pencil} className="h-3.5 w-3.5" />,
						onClick: () => {
							setEditValue(conv.title);
							setEditing(true);
						},
					},
					// Delete stays with admins. A viewer who can save a chat still
					// lacks conversation:delete, and the request would fail silently.
					...(canDelete
						? [
								{
									label: 'Delete',
									icon: <Icon name={IconName.Trash} className="h-3.5 w-3.5" />,
									onClick: () => setConfirmDelete(true),
									danger: true,
								} satisfies PopoverMenuItem,
							]
						: []),
				]}
				trigger={({ toggle }) => (
					<Button
						theme={ButtonTheme.IconNeutral}
						size={Size.SMALL}
						iconOnly
						type="button"
						onClick={toggle}
						aria-label="Conversation options"
					>
						<Icon name={IconName.DotsVertical} className="h-4 w-4" />
					</Button>
				)}
			/>

			{canDelete ? (
				<ConfirmModal
					open={confirmDelete}
					title="Delete Conversation"
					message="Are you sure you want to delete this conversation? This action cannot be undone."
					onConfirm={() => {
						setConfirmDelete(false);
						onDelete();
					}}
					onCancel={() => setConfirmDelete(false)}
				/>
			) : null}
		</li>
	);
}

export const ChatSidebar = ({
	conversations,
	activeId,
	onSelect,
	onNewChat,
	onRename,
	onDelete,
	isOpen,
	onToggle,
	sidebarLoading = false,
	collapsed = false,
	onCollapse,
}: ChatSidebarProps) => {
	const { data } = useSession();
	const appName = useAppName();
	const canDelete = data?.user
		? userCan({ id: data.user.id, role: data.user.role ?? null }, { conversation: ['delete'] })
		: false;

	return (
		<>
			{/* Mobile toggle */}
			<div className="fixed top-3 left-3 z-30 overflow-hidden rounded-lg border border-[var(--ff-border)] bg-[var(--ff-surface)] shadow-md lg:hidden">
				<Button
					theme={ButtonTheme.IconNeutral}
					size={Size.LARGE}
					iconOnly
					type="button"
					onClick={onToggle}
					aria-label="Toggle sidebar"
				>
					<Icon name={IconName.Menu} className="h-5 w-5" />
				</Button>
			</div>

			{/* Backdrop for mobile */}
			{isOpen && (
				<div
					className="fixed inset-0 z-20 bg-black/30 lg:hidden"
					onClick={onToggle}
					aria-hidden
				/>
			)}

			{/* Sidebar panel */}
			<aside
				className={`fixed inset-y-0 left-[76px] z-20 flex w-[min(296px,calc(100vw-84px))] ff-chat-side flex-col border-r border-[var(--ff-border)] bg-[var(--ff-surface)] transition-transform duration-200 lg:static lg:translate-x-0 ${
					isOpen
						? 'translate-x-0'
						: 'pointer-events-none invisible -translate-x-[calc(100%+76px)] lg:pointer-events-auto lg:visible'
				} ${collapsed ? 'lg:hidden' : ''}`}
			>
				<div className="flex h-[65px] w-full shrink-0 items-center border-b border-[var(--ff-border)] px-4">
					<Link href="/" className="flex items-center gap-3">
						<span
							className="flex h-7 w-7 items-center justify-center rounded-full bg-[var(--ff-accent)] text-[13px] text-[var(--ff-lime)]"
							aria-hidden
						>
							✦
						</span>
						<span className="text-sm font-semibold tracking-wide text-[var(--ff-fg)]">
							{appName}
						</span>
					</Link>
					{onCollapse && (
						<button
							type="button"
							onClick={onCollapse}
							className="ms-auto hidden h-8 w-8 items-center justify-center rounded-full text-zinc-500 hover:bg-[var(--ff-hover-bg)] hover:text-[var(--ff-accent-text)] lg:inline-flex"
							aria-label="Hide chat history"
							title="Hide chat history"
						>
							<svg
								viewBox="0 0 20 20"
								className="h-4 w-4"
								fill="none"
								stroke="currentColor"
								strokeWidth="1.6"
								aria-hidden
							>
								<rect x="3" y="4" width="14" height="12" rx="2" />
								<path d="M8 4v12" />
							</svg>
						</button>
					)}
				</div>

				<div className="px-3 py-3">
					<Button
						theme={ButtonTheme.Secondary}
						size={Size.REGULAR}
						type="button"
						onClick={onNewChat}
						iconPosition="left"
						full
					>
						<span className="text-lg leading-none text-[var(--ff-accent-text)]">+</span>
						New Chat
					</Button>
				</div>

				<nav className="flex-1 overflow-y-auto px-2 pb-2">
					{sidebarLoading ? (
						<div className="py-2" role="status" aria-label="Loading conversations">
							<SkeletonRows rows={8} />
						</div>
					) : conversations.length === 0 ? (
						<EmptyState
							variant={EmptyStateVariant.Inline}
							title="No conversations yet"
						/>
					) : (
						<ul className="space-y-0.5">
							{conversations.map((conv) => (
								<ConversationItem
									key={conv.id}
									conv={conv}
									isActive={activeId === conv.id}
									onSelect={() => onSelect(conv.id)}
									onRename={(title) => onRename(conv.id, title)}
									onDelete={() => onDelete(conv.id)}
									canDelete={canDelete}
								/>
							))}
						</ul>
					)}
				</nav>
			</aside>
		</>
	);
};
