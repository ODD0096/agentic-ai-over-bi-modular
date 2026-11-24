'use client';

/* The agent that speaks: its avatar and name above an answer. (The name stays "DotBadge" for the
   chat components that already use it; there is one agent, so `role` is no longer used.) */

import { AgentAvatar } from '@/components/personal/agents';
import { usePersonal } from '@/lib/personal/usePersonal';

export function DotBadge({ size = 26, fallback = 'ECL analyst' }: { role?: string; size?: number; fallback?: string }) {
	const agent = usePersonal()?.agent;
	return (
		<>
			<span className="ff-dot-avatar" aria-hidden style={{ width: size, height: size }}>
				<AgentAvatar look={agent?.look} size={size} />
			</span>
			<span data-no-translate={agent ? '' : undefined}>{agent?.name ?? fallback}</span>
		</>
	);
}
