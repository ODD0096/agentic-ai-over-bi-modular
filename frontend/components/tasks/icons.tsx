/* Status, priority and tool marks, drawn small and crisp like an issue tracker's. */

import type { Status, ToolKey } from './types';

export function StatusIcon({ status, size = 14 }: { status: Status; size?: number }) {
	const c = { backlog: '#9a9aa6', todo: '#6c6c76', in_progress: 'var(--ff-accent)', in_review: '#2f8a00', done: 'var(--ff-accent)', canceled: '#9a9aa6' }[status];
	return (
		<svg width={size} height={size} viewBox="0 0 14 14" aria-hidden style={{ flex: 'none' }}>
			{status === 'backlog' && <circle cx="7" cy="7" r="5.5" fill="none" stroke={c} strokeWidth="1.5" strokeDasharray="2.2 1.8" />}
			{status === 'todo' && <circle cx="7" cy="7" r="5.5" fill="none" stroke={c} strokeWidth="1.5" />}
			{status === 'in_progress' && (
				<>
					<circle cx="7" cy="7" r="5.5" fill="none" stroke={c} strokeWidth="1.5" />
					<path d="M7 3.5 A3.5 3.5 0 0 1 7 10.5 Z" fill={c} />
				</>
			)}
			{status === 'in_review' && (
				<>
					<circle cx="7" cy="7" r="5.5" fill="none" stroke={c} strokeWidth="1.5" />
					<path d="M7 3.5 A3.5 3.5 0 1 1 3.5 7 L7 7 Z" fill={c} />
				</>
			)}
			{status === 'done' && (
				<>
					<circle cx="7" cy="7" r="6.25" fill={c} />
					<path d="M4.3 7.1 6.2 9 9.8 5.2" fill="none" stroke="#fff" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
				</>
			)}
			{status === 'canceled' && (
				<>
					<circle cx="7" cy="7" r="6.25" fill={c} />
					<path d="M5 5 9 9M9 5 5 9" stroke="#fff" strokeWidth="1.5" strokeLinecap="round" />
				</>
			)}
		</svg>
	);
}

export function PriorityIcon({ priority, size = 14 }: { priority: number; size?: number }) {
	if (priority === 1)
		return (
			<svg width={size} height={size} viewBox="0 0 14 14" aria-hidden style={{ flex: 'none' }}>
				<rect x="1" y="1" width="12" height="12" rx="3" fill="#c4113a" />
				<path d="M7 3.6v4.2" stroke="#fff" strokeWidth="1.7" strokeLinecap="round" />
				<circle cx="7" cy="10.2" r="1" fill="#fff" />
			</svg>
		);
	const on = priority === 0 ? 0 : 5 - priority; // high 3 bars, medium 2, low 1
	return (
		<svg width={size} height={size} viewBox="0 0 14 14" aria-hidden style={{ flex: 'none' }}>
			{priority === 0 ? (
				<path d="M2.5 7h2M6 7h2M9.5 7h2" stroke="#9a9aa6" strokeWidth="1.5" strokeLinecap="round" />
			) : (
				[0, 1, 2].map((i) => <rect key={i} x={2 + i * 3.6} y={9 - i * 3} width="2.4" height={3 + i * 3} rx="0.8" fill={i < on ? 'var(--ff-fg)' : 'var(--ff-track)'} />)
			)}
		</svg>
	);
}

const TOOL_PATHS: Record<string, string> = {
	sql: 'M2 4c0-1.1 2.2-2 5-2s5 .9 5 2-2.2 2-5 2-5-.9-5-2Zm0 0v6c0 1.1 2.2 2 5 2s5-.9 5-2V4M2 7c0 1.1 2.2 2 5 2s5-.9 5-2',
	web_search: 'M7 1.5a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11Zm-5.5 5.5h11M7 1.5c1.6 1.6 2.4 3.4 2.4 5.5S8.6 10.9 7 12.5C5.4 10.9 4.6 9.1 4.6 7S5.4 3.1 7 1.5Z',
	search_plugin: 'M5 2h4l3 3v7H2V2h3Zm4 0v3h3',
	draft_email: 'M1.5 3.5h11v7h-11v-7Zm0 0L7 8l5.5-4.5',
	dashboard_report: 'M2 12V7m3.3 5V4m3.4 8V6M12 12V2',
	write_page: 'M3 1.5h5.5L11 4v8.5H3v-11ZM5 6h4M5 8.5h4',
	write_report: 'M3 1.5h8v11H3v-11ZM5 4.5h4M5 7h4M5 9.5h2.5',
	finish: 'M3 7.4 5.8 10 11 4',
	think: 'M7 2a4 4 0 0 0-2.5 7.1V11h5V9.1A4 4 0 0 0 7 2Z',
};

export function ToolIcon({ tool, size = 14 }: { tool: string; size?: number }) {
	const d = TOOL_PATHS[tool];
	return (
		<svg width={size} height={size} viewBox="0 0 14 14" aria-hidden style={{ flex: 'none' }}>
			{d ? <path d={d} fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" /> : <circle cx="7" cy="7" r="2" fill="currentColor" />}
		</svg>
	);
}

export const TOOL_NAME: Record<string, string> = {
	sql: 'SQL query',
	web_search: 'Web search',
	search_plugin: 'Plugin search',
	draft_email: 'Email draft',
	dashboard_report: 'Dashboard report',
	write_page: 'Page',
	write_report: 'Report',
	finish: 'Finished',
	think: 'Thinking',
};

export const TOOL_KEYS: ToolKey[] = ['sql', 'web', 'plugins', 'email', 'reports', 'canvas'];
export const TOOL_SHORT: Record<ToolKey, string> = {
	sql: 'SQL',
	web: 'Web search',
	plugins: 'Plugins',
	email: 'Email drafts',
	reports: 'Reports',
	canvas: 'Pages',
};
