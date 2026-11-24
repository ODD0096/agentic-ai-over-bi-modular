/* The page editor's own pieces (TipTap 3): a saved chat answer, a comment anchored to text, the
   highlight on a request to the agent, and "@<agent> <instruction>" + Enter that asks the agent to
   write into the page. */

import { Extension, Mark, Node, ReactNodeViewRenderer, mergeAttributes } from '@tiptap/react';
import { ANSWER_NODE } from '@/lib/canvas/answer';
import { AnswerView } from './AnswerView';

/** A chat answer saved to the page: one atom block; its content is attrs.data (lib/canvas/answer.ts). */
export const AnswerNode = Node.create({
	name: ANSWER_NODE,
	group: 'block',
	atom: true,
	selectable: true,
	draggable: true,
	addAttributes() {
		return {
			data: {
				default: '',
				parseHTML: (el) => el.getAttribute('data-answer') ?? '',
				renderHTML: (attrs) => ({ 'data-answer': attrs.data }),
			},
		};
	},
	parseHTML() {
		return [{ tag: 'div[data-ecl-answer]' }];
	},
	renderHTML({ HTMLAttributes }) {
		return ['div', mergeAttributes(HTMLAttributes, { 'data-ecl-answer': '' })];
	},
	addNodeView() {
		return ReactNodeViewRenderer(AnswerView);
	},
});

/** Highlighted text a comment thread hangs on; the thread is stored by the API under commentId. */
export const CommentMark = Mark.create({
	name: 'comment',
	inclusive: false,
	addAttributes() {
		return {
			commentId: {
				default: null,
				parseHTML: (el) => el.getAttribute('data-comment-id'),
				renderHTML: (attrs) => (attrs.commentId ? { 'data-comment-id': attrs.commentId } : {}),
			},
		};
	},
	parseHTML() {
		return [{ tag: 'span[data-comment-id]' }];
	},
	renderHTML({ HTMLAttributes }) {
		return ['span', mergeAttributes(HTMLAttributes, { class: 'cv-comment' }), 0];
	},
});

/** The request to the agent stays in the page, highlighted, above what the agent wrote. */
export const AgentRequestMark = Mark.create({
	name: 'agentRequest',
	inclusive: false,
	parseHTML() {
		return [{ tag: 'mark[data-agent-request]' }];
	},
	renderHTML({ HTMLAttributes }) {
		return ['mark', mergeAttributes(HTMLAttributes, { 'data-agent-request': '', class: 'cv-request' }), 0];
	},
});

export type AgentPromptEvent = { instruction: string; from: number; to: number };

/** "@<agent> <instruction>" then Enter: the paragraph becomes a request and the agent writes below it. */
export const AgentPrompt = Extension.create<{ onPrompt: (e: AgentPromptEvent) => boolean }>({
	name: 'agentPrompt',
	addOptions() {
		return { onPrompt: () => false };
	},
	addKeyboardShortcuts() {
		return {
			Enter: ({ editor }) => {
				const { $from, empty } = editor.state.selection;
				if (!empty || $from.parent.type.name !== 'paragraph') return false;
				const para = $from.parent;
				let agentAt = -1;
				para.forEach((child, offset) => {
					if (agentAt < 0 && child.type.name === 'mention' && child.attrs.id === 'agent') agentAt = offset;
				});
				if (agentAt < 0) return false;
				const instruction = textAfterMention(para);
				if (!instruction) return false;
				const from = $from.before();
				return this.options.onPrompt({ instruction, from, to: from + para.nodeSize });
			},
		};
	},
});

function textAfterMention(para: import('@tiptap/pm/model').Node): string {
	let seen = false;
	let out = '';
	para.forEach((child) => {
		if (child.type.name === 'mention' && child.attrs.id === 'agent' && !seen) {
			seen = true;
			return;
		}
		if (seen) out += child.isText ? child.text : child.type.name === 'mention' ? `@${child.attrs.label ?? ''}` : '';
	});
	return out.trim();
}

/** Where a comment's highlight is in the page now (it moves as people edit). */
export function markRange(doc: import('@tiptap/pm/model').Node, markId: string): { from: number; to: number; text: string } | null {
	let from = -1;
	let to = -1;
	let text = '';
	doc.descendants((node, pos) => {
		if (node.isText && node.marks.some((m) => m.type.name === 'comment' && m.attrs.commentId === markId)) {
			if (from < 0) from = pos;
			to = pos + node.nodeSize;
			text += node.text ?? '';
		}
	});
	return from < 0 ? null : { from, to, text };
}
