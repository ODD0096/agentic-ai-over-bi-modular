'use client';

/* The agent's look: one of the 3D figures (the product owner's renders, cut out in public/agents/),
   or an uploaded picture. Small sizes use the head-and-shoulders crop, large ones the whole figure. */

import { DotAvatar, type DotLook } from '@/components/dots/DotArt';

export type AgentLook = { kind: 'figure'; id: string } | { kind: 'upload'; src: string } | DotLook;

/** Each figure, with the Arabic dialect and voice that fit its dress (used by voice mode). */
export const AGENT_FIGURES: { id: string; name: string; note: string; dialect: 'ae' | 'sa' | 'qa' | 'eg' | 'ma'; gender: 'male' | 'female' }[] = [
	{ id: 'khalid', name: 'Khalid', note: 'White ghutra and agal', dialect: 'qa', gender: 'male' },
	{ id: 'rashid', name: 'Rashid', note: 'Ghutra, agal and beard', dialect: 'ae', gender: 'male' },
	{ id: 'faisal', name: 'Faisal', note: 'Red shemagh and agal', dialect: 'sa', gender: 'male' },
	{ id: 'youssef', name: 'Youssef', note: 'Fez and djellaba', dialect: 'ma', gender: 'male' },
	{ id: 'omar', name: 'Omar', note: 'Taqiyah and jalabiya', dialect: 'eg', gender: 'male' },
	{ id: 'noura', name: 'Noura', note: 'Black abaya and shayla', dialect: 'sa', gender: 'female' },
	{ id: 'mariam', name: 'Mariam', note: 'Black abaya, gold trim', dialect: 'ae', gender: 'female' },
	{ id: 'aisha', name: 'Aisha', note: 'Maroon thobe, cream shayla', dialect: 'qa', gender: 'female' },
	{ id: 'nour', name: 'Nour', note: 'Cream robe, gold detail', dialect: 'eg', gender: 'female' },
	{ id: 'salma', name: 'Salma', note: 'Black abaya and headscarf', dialect: 'ma', gender: 'female' },
];
// the Chief of Staff's default look (owner, 20 Nov 2026): Salma
export const DEFAULT_AGENT_LOOK: AgentLook = { kind: 'figure', id: 'salma' };

const isFigure = (l: AgentLook | null | undefined): l is { kind: 'figure'; id: string } =>
	!!l && l.kind === 'figure' && AGENT_FIGURES.some((f) => f.id === (l as { id?: string }).id);

export function figureName(look: AgentLook | null | undefined): string {
	const l = look ?? DEFAULT_AGENT_LOOK;
	if (isFigure(l)) return AGENT_FIGURES.find((f) => f.id === l.id)!.name;
	return l.kind === 'upload' ? 'Your picture' : 'Classic figure';
}

/** The agent's avatar at any size; `whole` shows the full figure instead of the head crop. */
export function AgentAvatar({ look, size = 32, whole, className }: { look?: AgentLook | null; size?: number; whole?: boolean; className?: string }) {
	const l = look ?? DEFAULT_AGENT_LOOK;
	if (l.kind === 'upload' && 'src' in l && l.src) {
		// eslint-disable-next-line @next/next/no-img-element
		return <img src={l.src} alt="" width={size} height={size} className={className} style={{ width: size, height: size, borderRadius: '50%', objectFit: 'cover' }} />;
	}
	if (isFigure(l)) {
		const full = whole ?? size > 72;
		return (
			// eslint-disable-next-line @next/next/no-img-element
			<img
				src={`/agents/${l.id}${full ? '' : '-bust'}.webp`}
				alt=""
				width={size}
				height={size}
				className={className}
				draggable={false}
				style={{ width: size, height: size, objectFit: 'contain', borderRadius: full ? 0 : '50%', background: full ? 'transparent' : 'var(--ff-accent-soft)' }}
			/>
		);
	}
	return <DotAvatar look={l as DotLook} size={size} className={className} />;
}
