'use client';

/* The page editor: TipTap on a shared Yjs document, synced live through the collab server.
   Everyone on the page sees the others' carets and names; the agent shows as a participant while it
   works. Select text to comment or to ask the agent; "@<agent> <instruction>" + Enter makes the agent
   write into the page. */

import { useEffect, useMemo, useRef, useState } from 'react';
import { EditorContent, useEditor, type Editor } from '@tiptap/react';
import { BubbleMenu } from '@tiptap/react/menus';
import StarterKit from '@tiptap/starter-kit';
import Collaboration from '@tiptap/extension-collaboration';
import CollaborationCaret from '@tiptap/extension-collaboration-caret';
import Placeholder from '@tiptap/extension-placeholder';
import Mention from '@tiptap/extension-mention';
import { HocuspocusProvider } from '@hocuspocus/provider';
import * as Y from 'yjs';
import { canvasApi, collabToken, colourOf, type AgentInfo, type Person } from '@/lib/canvas/api';
import { markdownToBlocks } from '@/lib/canvas/markdown';
import { AgentPrompt, AgentRequestMark, AnswerNode, CommentMark, type AgentPromptEvent } from './extensions';
import { mentionSuggestion } from './mentions';
import styles from './canvas.module.css';

export type SaveState = 'connecting' | 'saved' | 'saving' | 'offline' | 'denied';
export type PresenceEntry = { key: string; name: string; color: string; agent?: { name: string; look: AgentInfo['look']; task: string } };
export type Collab = { doc: Y.Doc; provider: HocuspocusProvider };

type Props = {
	pageId: number;
	canEdit: boolean;
	me: { id: string; name: string };
	agent: AgentInfo;
	people: Person[];
	compact?: boolean;
	activeMark?: string | null;
	onReady?: (editor: Editor | null, collab: Collab | null) => void;
	onStatus?: (s: SaveState) => void;
	onPresence?: (list: PresenceEntry[]) => void;
	onComment?: (markId: string, anchor: string, askAgent: boolean) => void;
	onThreadClick?: (markId: string) => void;
	onNotice?: (text: string) => void;
};

const newId = () => (typeof crypto !== 'undefined' && 'randomUUID' in crypto ? crypto.randomUUID().slice(0, 12) : Math.random().toString(36).slice(2, 14));

export function CanvasEditor(props: Props) {
	const { pageId, canEdit, me, agent, people } = props;
	const [collab, setCollab] = useState<Collab | null>(null);
	const [failed, setFailed] = useState<string | null>(null);
	const live = useRef(props);
	useEffect(() => {
		live.current = props;
	});

	// one Yjs document and provider per page
	useEffect(() => {
		let alive = true;
		let made: Collab | null = null;
		collabToken(pageId)
			.then(({ url, token }) => {
				if (!alive) return;
				const doc = new Y.Doc();
				let first = true;
				const provider = new HocuspocusProvider({
					url,
					name: `page:${pageId}`,
					document: doc,
					// the first connection uses the token in hand; reconnections ask for a fresh one
					token: async () => {
						if (first) {
							first = false;
							return token;
						}
						return (await collabToken(pageId)).token;
					},
					onAuthenticationFailed: () => live.current.onStatus?.('denied'),
				});
				made = { doc, provider };
				setCollab(made);
			})
			.catch((e: unknown) => alive && setFailed(e instanceof Error ? e.message : 'This page cannot be opened'));
		return () => {
			alive = false;
			made?.provider.destroy();
			made?.doc.destroy();
			setCollab(null);
		};
	}, [pageId]);

	// save state and presence from the provider
	useEffect(() => {
		if (!collab) return;
		const { provider } = collab;
		let connected = false;
		const report = () => {
			const unsynced = provider.unsyncedChanges ?? 0;
			live.current.onStatus?.(!connected ? 'offline' : unsynced > 0 ? 'saving' : 'saved');
		};
		const onStatus = ({ status }: { status: string }) => {
			connected = status === 'connected';
			if (status === 'connecting') live.current.onStatus?.('connecting');
			else report();
		};
		const onAwareness = () => {
			const list: PresenceEntry[] = [];
			provider.awareness?.getStates().forEach((s, clientId) => {
				const st = s as { user?: { name: string; color: string; id?: string }; agent?: PresenceEntry['agent'] | null };
				if (st.user) list.push({ key: `u${clientId}`, name: st.user.name, color: st.user.color, agent: st.agent ?? undefined });
			});
			live.current.onPresence?.(list);
		};
		live.current.onStatus?.('connecting');
		provider.on('status', onStatus);
		provider.on('synced', report);
		provider.on('unsyncedChanges', report);
		provider.awareness?.on('change', onAwareness);
		return () => {
			provider.off('status', onStatus);
			provider.off('synced', report);
			provider.off('unsyncedChanges', report);
			provider.awareness?.off('change', onAwareness);
		};
	}, [collab]);

	const peopleRef = useRef(people);
	const agentRef = useRef(agent);
	useEffect(() => {
		peopleRef.current = people;
		agentRef.current = agent;
	}, [people, agent]);
	const promptRef = useRef<(e: AgentPromptEvent) => boolean>(() => false);

	const extensions = useMemo(() => {
		if (!collab) return null;
		return [
			StarterKit.configure({ undoRedo: false, link: { openOnClick: false, autolink: true } }),
			Collaboration.configure({ document: collab.doc }),
			CollaborationCaret.configure({ provider: collab.provider, user: { name: me.name, color: colourOf(me.id), id: me.id } }),
			Placeholder.configure({ placeholder: `Write, or type @ to ask ${agent.name} or mention a colleague…` }),
			Mention.configure({
				HTMLAttributes: { class: 'cv-mention' },
				renderText: ({ node }) => (String(node.attrs.id).startsWith('date:') ? String(node.attrs.label ?? '') : `@${node.attrs.label ?? ''}`),
				renderHTML: ({ node, options }) => [
					'span',
					{ ...options.HTMLAttributes, 'data-kind': String(node.attrs.id).split(':')[0] },
					String(node.attrs.id).startsWith('date:') ? String(node.attrs.label ?? '') : `@${node.attrs.label ?? ''}`,
				],
				suggestion: mentionSuggestion(() => ({ agent: agentRef.current, people: peopleRef.current, meId: me.id })),
			}),
			AnswerNode,
			CommentMark,
			AgentRequestMark,
			AgentPrompt.configure({ onPrompt: (e) => promptRef.current(e) }),
		];
		// the editor is made once per page connection; names and lists are read through refs
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [collab]);

	const editor = useEditor(
		{
			immediatelyRender: false,
			editable: canEdit,
			extensions: extensions ?? [StarterKit],
			editorProps: {
				attributes: { class: `${styles.prose} ${props.compact ? styles.proseCompact : ''}`, 'data-no-translate': '' },
				handleClick: (view, pos) => {
					const marks = view.state.doc.resolve(pos).marks();
					const c = marks.find((m) => m.type.name === 'comment');
					if (c?.attrs.commentId) live.current.onThreadClick?.(String(c.attrs.commentId));
					return false;
				},
			},
		},
		[extensions],
	);

	useEffect(() => {
		editor?.setEditable(canEdit);
	}, [editor, canEdit]);

	// Ready only when the editor is the shared one (useEditor briefly keeps the previous editor while it
	// makes the new one) and the page has synced: an answer saved before that would land in a throw-away
	// editor or before the page's own content.
	useEffect(() => {
		const shared = !!editor && !editor.isDestroyed && editor.extensionManager.extensions.some((e) => e.name === 'collaboration');
		if (!extensions || !collab || !shared) {
			live.current.onReady?.(null, null);
			return;
		}
		const provider = collab.provider as typeof collab.provider & { isSynced?: boolean };
		const ready = () => live.current.onReady?.(editor, collab);
		if (provider.isSynced) {
			ready();
			return;
		}
		provider.on('synced', ready);
		return () => {
			provider.off('synced', ready);
		};
	}, [editor, collab, extensions]);

	// "@<agent> <instruction>" + Enter: the agent writes into the page under the request
	useEffect(() => {
		promptRef.current = ({ instruction, from, to }) => {
			if (!editor || !collab || !canEdit) return false;
			editor
				.chain()
				.setTextSelection({ from: from + 1, to: to - 1 })
				.setMark('agentRequest')
				.setTextSelection(to - 1)
				.run();
			const a = agentRef.current;
			collab.provider.setAwarenessField('agent', { name: a.name, look: a.look, task: 'writing' });
			canvasApi
				.agent(pageId, { mode: 'write', instruction })
				.then((r) => {
					let at = -1;
					// under the request paragraph, wherever it is now (others may have edited meanwhile)
					editor.state.doc.descendants((node, pos) => {
						if (node.type.name !== 'paragraph') return true;
						let marked = false;
						node.descendants((n) => {
							if (n.marks.some((m) => m.type.name === 'agentRequest')) marked = true;
						});
						if (marked && node.textContent.includes(instruction.slice(0, 40))) at = pos + node.nodeSize;
						return false;
					});
					const blocks = markdownToBlocks(r.text);
					if (!r.grounded && r.ungrounded_numbers.length)
						blocks.push({ type: 'paragraph', content: [{ type: 'text', text: `Check these figures: they are not in this page — ${r.ungrounded_numbers.join(', ')}.`, marks: [{ type: 'italic' }] }] });
					editor.chain().insertContentAt(at >= 0 ? at : editor.state.doc.content.size, blocks).run();
				})
				.catch((e: unknown) => live.current.onNotice?.(e instanceof Error ? e.message : `${a.name} could not write this`))
				.finally(() => collab.provider.setAwarenessField('agent', null));
			return true;
		};
	}, [editor, collab, canEdit, pageId]);

	if (failed) return <p className={styles.errMsg}>{failed}</p>;
	if (!collab || !editor || !extensions) return <div className={styles.editorSkel} aria-busy="true" />;

	const selectionText = () => {
		const { from, to } = editor.state.selection;
		return editor.state.doc.textBetween(from, to, ' ').trim();
	};
	const startComment = (askAgent: boolean) => {
		const anchor = selectionText();
		if (!anchor) return;
		const id = newId();
		editor.chain().focus().setMark('comment', { commentId: id }).run();
		props.onComment?.(id, anchor, askAgent);
	};

	return (
		<div className={styles.editorWrap}>
			{props.activeMark && (
				<style>{`.cv-comment[data-comment-id="${props.activeMark.replace(/[^\w-]/g, '')}"]{background:color-mix(in srgb, var(--ff-accent) 28%, transparent);box-shadow:0 2px 0 var(--ff-accent-text)}`}</style>
			)}
			<BubbleMenu
				editor={editor}
				shouldShow={({ editor: ed, from, to }) => from !== to && ed.isEditable && !ed.isActive('eclAnswer')}
				className={styles.bubble}
			>
				<button type="button" onClick={() => editor.chain().focus().toggleBold().run()} className={editor.isActive('bold') ? styles.bubbleOn : undefined} aria-label="Bold">
					<b>B</b>
				</button>
				<button type="button" onClick={() => editor.chain().focus().toggleItalic().run()} className={editor.isActive('italic') ? styles.bubbleOn : undefined} aria-label="Italic">
					<i>I</i>
				</button>
				<button type="button" onClick={() => editor.chain().focus().toggleHeading({ level: 2 }).run()} className={editor.isActive('heading', { level: 2 }) ? styles.bubbleOn : undefined} aria-label="Heading">
					H
				</button>
				<span className={styles.bubbleSep} aria-hidden />
				<button type="button" onClick={() => startComment(false)}>
					Comment
				</button>
				<button type="button" className={styles.bubbleAsk} onClick={() => startComment(true)}>
					Ask {agent.name}
				</button>
			</BubbleMenu>
			<EditorContent editor={editor} />
		</div>
	);
}

/** Replace the text under a comment's highlight (an agent rewrite, or its Undo), keeping the highlight. */
export function replaceAtMark(editor: Editor, markId: string, text: string): boolean {
	let from = -1;
	let to = -1;
	editor.state.doc.descendants((node, pos) => {
		if (node.isText && node.marks.some((m) => m.type.name === 'comment' && m.attrs.commentId === markId)) {
			if (from < 0) from = pos;
			to = pos + node.nodeSize;
		}
	});
	if (from < 0) return false;
	return editor
		.chain()
		.insertContentAt({ from, to }, { type: 'text', text, marks: [{ type: 'comment', attrs: { commentId: markId } }] })
		.run();
}

/** Take a comment's highlight away (a comment that was cancelled, or deleted). */
export function removeMark(editor: Editor, markId: string) {
	const { tr } = editor.state;
	const type = editor.schema.marks.comment;
	editor.state.doc.descendants((node, pos) => {
		const m = node.marks.find((x) => x.type === type && x.attrs.commentId === markId);
		if (node.isText && m) tr.removeMark(pos, pos + node.nodeSize, m);
	});
	if (tr.docChanged) editor.view.dispatch(tr);
}
