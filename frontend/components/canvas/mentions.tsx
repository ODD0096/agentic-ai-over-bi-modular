'use client';

/* The @-menu in a page: the agent, colleagues, and Today / Tomorrow / Yesterday. A mention is stored
   with id "agent", "person:<user id>" or "date:<yyyy-mm-dd>". */

import { useImperativeHandle, useState, type Ref } from 'react';
import { ReactRenderer } from '@tiptap/react';
import type { SuggestionOptions, SuggestionProps, SuggestionKeyDownProps } from '@tiptap/suggestion';
import { AgentAvatar } from '@/components/personal/agents';
import type { AgentInfo, Person } from '@/lib/canvas/api';
import { colourOf, initials } from '@/lib/canvas/api';
import styles from './canvas.module.css';

export type MentionOption = { id: string; label: string; kind: 'agent' | 'person' | 'date'; sub?: string };

const DAY = 86400000;
const fmtDay = (d: Date) => d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
const iso = (d: Date) => d.toISOString().slice(0, 10);

export function mentionOptions(query: string, agent: AgentInfo | null, people: Person[], meId?: string): MentionOption[] {
	const q = query.toLowerCase();
	const now = new Date();
	const dates: MentionOption[] = [
		['Today', now],
		['Tomorrow', new Date(now.getTime() + DAY)],
		['Yesterday', new Date(now.getTime() - DAY)],
	].map(([name, d]) => ({ id: `date:${iso(d as Date)}`, label: `${name} (${fmtDay(d as Date)})`, kind: 'date', sub: name as string }));
	const out: MentionOption[] = [];
	if (agent && (!q || agent.name.toLowerCase().includes(q))) out.push({ id: 'agent', label: agent.name, kind: 'agent', sub: 'Your agent' });
	for (const p of people) {
		if (p.id === meId) continue;
		if (!q || p.name.toLowerCase().includes(q) || p.email.toLowerCase().includes(q)) out.push({ id: `person:${p.id}`, label: p.name, kind: 'person', sub: p.email });
	}
	return [...out.slice(0, 8), ...dates.filter((d) => !q || d.label.toLowerCase().includes(q))];
}

type MenuHandle = { onKeyDown: (p: SuggestionKeyDownProps) => boolean };

function MentionMenu({
	items,
	command,
	agent,
	ref,
}: {
	items: MentionOption[];
	command: (o: { id: string; label: string }) => void;
	agent: AgentInfo | null;
	ref?: Ref<MenuHandle>;
}) {
	const [active, setActive] = useState(0);
	const [lastItems, setLastItems] = useState(items);
	if (lastItems !== items) {
		setLastItems(items);
		setActive(0);
	}
	const pick = (i: number) => {
		const o = items[i];
		if (o) command({ id: o.id, label: o.label });
	};
	useImperativeHandle(ref, () => ({
		onKeyDown: ({ event }) => {
			if (event.key === 'ArrowDown') {
				setActive((a) => (a + 1) % Math.max(items.length, 1));
				return true;
			}
			if (event.key === 'ArrowUp') {
				setActive((a) => (a - 1 + items.length) % Math.max(items.length, 1));
				return true;
			}
			if (event.key === 'Enter' || event.key === 'Tab') {
				pick(active);
				return true;
			}
			return false;
		},
	}));
	if (!items.length) return <div className={styles.menu}>No match</div>;
	const groups: [string, MentionOption['kind']][] = [
		['Add', 'agent'],
		['People', 'person'],
		['Dates', 'date'],
	];
	return (
		<div className={styles.menu} role="listbox" aria-label="Mention">
			{groups.map(([title, kind]) => {
				const list = items.map((o, i) => ({ o, i })).filter(({ o }) => o.kind === kind);
				if (!list.length) return null;
				return (
					<div key={kind}>
						<p className={styles.menuGroup}>{title}</p>
						{list.map(({ o, i }) => (
							<button
								key={o.id}
								type="button"
								role="option"
								aria-selected={i === active}
								className={i === active ? styles.menuItemOn : styles.menuItem}
								onMouseDown={(e) => {
									e.preventDefault();
									pick(i);
								}}
							>
								{o.kind === 'agent' ? (
									<AgentAvatar look={agent?.look ?? null} size={22} />
								) : o.kind === 'person' ? (
									<span className={styles.avatarSm} style={{ background: colourOf(o.id) }} aria-hidden>
										{initials(o.label)}
									</span>
								) : (
									<span className={styles.dateDot} aria-hidden>
										◷
									</span>
								)}
								<span data-no-translate={o.kind === 'person' ? '' : undefined}>{o.kind === 'date' ? o.sub : o.label}</span>
								{o.kind === 'agent' && <small>Ask {o.label}</small>}
								{o.kind === 'date' && <small>{o.label.replace(/^.*\((.*)\)$/, '$1')}</small>}
							</button>
						))}
					</div>
				);
			})}
		</div>
	);
}

/** The suggestion config for TipTap's Mention: the menu sits under the caret, in the page layer. */
export function mentionSuggestion(source: () => { agent: AgentInfo | null; people: Person[]; meId?: string }): Omit<SuggestionOptions<MentionOption>, 'editor'> {
	return {
		char: '@',
		items: ({ query }) => {
			const s = source();
			return mentionOptions(query, s.agent, s.people, s.meId);
		},
		render: () => {
			let renderer: ReactRenderer<MenuHandle> | null = null;
			let box: HTMLDivElement | null = null;
			const place = (props: SuggestionProps<MentionOption>) => {
				const r = props.clientRect?.();
				if (!box || !r) return;
				const top = Math.min(r.bottom + 6, window.innerHeight - 280);
				const left = Math.min(Math.max(r.left, 8), window.innerWidth - 268);
				box.style.transform = `translate(${Math.round(left)}px, ${Math.round(top)}px)`;
			};
			return {
				onStart: (props) => {
					box = document.createElement('div');
					box.className = styles.menuLayer;
					document.body.appendChild(box);
					renderer = new ReactRenderer(MentionMenu, {
						props: { items: props.items, command: props.command, agent: source().agent },
						editor: props.editor,
					});
					box.appendChild(renderer.element);
					place(props);
				},
				onUpdate: (props) => {
					renderer?.updateProps({ items: props.items, command: props.command, agent: source().agent });
					place(props);
				},
				onKeyDown: (props) => {
					if (props.event.key === 'Escape') {
						box?.remove();
						box = null;
						return true;
					}
					return renderer?.ref?.onKeyDown(props) ?? false;
				},
				onExit: () => {
					renderer?.destroy();
					renderer = null;
					box?.remove();
					box = null;
				},
			};
		},
	};
}
