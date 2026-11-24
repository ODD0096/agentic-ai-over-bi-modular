'use client';

/* The agent on stage: its 3D figure, alive. It breathes and sways when idle, leans in and reacts to
   your voice level while listening, shows a thought bubble while thinking, and talks with lip-sync while
   speaking: a mouth drawn per viseme on a skin patch over the figure's own smile (anchors.ts), eyelids
   that blink, and a slight nod that follows how open the mouth is (no bounce). An uploaded picture pulses instead. */

import { useSyncExternalStore, type CSSProperties } from 'react';
import {
	AGENT_FIGURES,
	AgentAvatar,
	DEFAULT_AGENT_LOOK,
	type AgentLook,
} from '@/components/personal/agents';
import type { MouthStore } from '@/lib/voice/mouth';
import type { Viseme } from '@/lib/voice/visemes';
import { ANCHORS, mix, type Anchor } from './anchors';
import styles from './voice.module.css';

export type StageState = 'idle' | 'listening' | 'thinking' | 'speaking';

const STATUS: Record<StageState, string> = {
	idle: 'Ready',
	listening: 'Listening',
	thinking: 'Thinking',
	speaking: 'Speaking',
};

export function AgentStage({
	look,
	name,
	state,
	mouth,
	compact,
}: {
	look?: AgentLook | null;
	name: string;
	state: StageState;
	mouth: MouthStore;
	compact?: boolean;
}) {
	const m = useSyncExternalStore(mouth.subscribe, mouth.get, mouth.get);
	const l = look ?? DEFAULT_AGENT_LOOK;
	const figure =
		l.kind === 'figure' && 'id' in l && AGENT_FIGURES.some((f) => f.id === l.id) ? l.id : null;
	const anchor = figure ? ANCHORS[figure] : null;
	const talking = state === 'speaking' ? m.open : 0;
	const bob: CSSProperties = {
		// no bounce: only a slight nod with the words (the figure is one picture, so the head cannot move on its own)
		transform: `rotate(${(talking * 0.35).toFixed(2)}deg)`,
	};
	const ring =
		state === 'listening'
			? 0.25 + m.level * 0.75
			: state === 'speaking'
				? 0.3 + talking * 0.5
				: 0;
	return (
		<div className={`${styles.stage} ${compact ? styles.stageCompact : ''}`} data-state={state}>
			<div className={styles.stageFigure}>
				<span
					className={styles.ring}
					style={{
						opacity: ring,
						transform: `scale(${(0.92 + ring * 0.12).toFixed(3)})`,
					}}
					aria-hidden
				/>
				{state === 'thinking' && (
					<span className={styles.thought} aria-hidden>
						<i />
						<i />
						<i />
					</span>
				)}
				<div className={styles.breathe}>
					<div
						className={
							state === 'listening' ? `${styles.sway} ${styles.lean}` : styles.sway
						}
					>
						<div className={styles.bob} style={bob}>
							{figure && anchor ? (
								<div className={styles.figureBox}>
									{/* eslint-disable-next-line @next/next/no-img-element */}
									<img
										src={`/agents/${figure}.webp`}
										alt=""
										draggable={false}
										className={styles.figureImg}
									/>
									<Face
										anchor={anchor}
										viseme={state === 'speaking' ? m.viseme : 'rest'}
									/>
								</div>
							) : (
								<div
									className={styles.pictureBox}
									style={{
										transform: `scale(${(1 + talking * 0.05).toFixed(3)})`,
									}}
								>
									<AgentAvatar look={l} size={compact ? 120 : 200} whole />
								</div>
							)}
						</div>
					</div>
				</div>
			</div>
			<div className={styles.stageName}>
				<b data-no-translate>{name}</b>
				<span className={styles.status} role="status" aria-live="polite">
					<span className={styles.statusDot} aria-hidden />
					{STATUS[state]}
				</span>
			</div>
		</div>
	);
}

/** Eyelids and the talking mouth over the figure, in the image's own 512 × 512 coordinates. */
function Face({ anchor: a, viseme }: { anchor: Anchor; viseme: Viseme }) {
	const [mx, my] = a.mouth;
	const skin = mix(a.skin[0], a.skin[1]);
	const lid = mix(a.skin[0], a.skin[1], 0.5, 0.06);
	const id = `f${Math.round(mx)}${Math.round(my)}`;
	const k = a.mw;
	const top = my - a.mh * 0.35; // the top of the opening, under the moustache
	return (
		<svg className={styles.face} viewBox="0 0 512 512" aria-hidden>
			<defs>
				<radialGradient id={`${id}p`} cx="50%" cy="40%" r="60%">
					<stop offset="0%" stopColor={skin} />
					<stop offset="75%" stopColor={skin} />
					<stop offset="100%" stopColor={a.skin[2]} />
				</radialGradient>
				<filter id={`${id}b`} x="-30%" y="-30%" width="160%" height="160%">
					<feGaussianBlur stdDeviation="1.4" />
				</filter>
				<radialGradient id={`${id}t`} cx="50%" cy="30%" r="70%">
					<stop offset="0%" stopColor="#e88a86" />
					<stop offset="100%" stopColor="#b5504f" />
				</radialGradient>
			</defs>
			{a.eyes.map(([ex, ey], i) => (
				<ellipse
					key={i}
					className={styles.lid}
					cx={ex}
					cy={ey}
					rx={a.ew * 0.66}
					ry={a.eh * 0.62}
					fill={lid}
				/>
			))}
			<g className={viseme === 'rest' ? styles.mouthOff : styles.mouthOn}>
				<ellipse
					cx={mx}
					cy={my + 1}
					rx={k * 0.6}
					ry={a.mh * 0.78}
					fill={`url(#${id}p)`}
					filter={`url(#${id}b)`}
				/>
				<g transform={`translate(${mx} ${top})`}>
					<MouthShape v={viseme} k={k} tongue={`url(#${id}t)`} />
				</g>
			</g>
		</svg>
	);
}

const INK = '#2a120e';
const TEETH = '#fffaf2';

/** One mouth shape, origin at the top centre of the opening, k = the resting smile's width. */
function MouthShape({ v, k, tongue }: { v: Viseme; k: number; tongue: string }) {
	const open = (w: number, h: number, sag = 0.06) =>
		`M ${-w * k} 0 Q 0 ${-sag * k} ${w * k} 0 Q ${w * 0.9 * k} ${h * k} 0 ${h * k} Q ${-w * 0.9 * k} ${h * k} ${-w * k} 0 Z`;
	const gloss = (w: number) => (
		<ellipse
			cx={-w * 0.35 * k}
			cy={0.07 * k}
			rx={0.07 * k}
			ry={0.03 * k}
			fill="#fff"
			opacity="0.35"
		/>
	);
	switch (v) {
		case 'rest':
		case 'M':
			return (
				<path
					d={`M ${-0.4 * k} ${0.02 * k} Q 0 ${0.11 * k} ${0.4 * k} ${0.02 * k}`}
					stroke={INK}
					strokeWidth={0.075 * k}
					strokeLinecap="round"
					fill="none"
				/>
			);
		case 'A':
			return (
				<g>
					<path d={open(0.4, 0.56)} fill={INK} />
					<path
						d={`M ${-0.3 * k} ${0.03 * k} Q 0 ${-0.01 * k} ${0.3 * k} ${0.03 * k} L ${0.28 * k} ${0.1 * k} Q 0 ${0.08 * k} ${-0.28 * k} ${0.1 * k} Z`}
						fill={TEETH}
					/>
					<ellipse cx="0" cy={0.44 * k} rx={0.22 * k} ry={0.1 * k} fill={tongue} />
					{gloss(0.4)}
				</g>
			);
		case 'E':
			return (
				<g>
					<path d={open(0.46, 0.27, 0.04)} fill={INK} />
					<path
						d={`M ${-0.36 * k} ${0.02 * k} Q 0 ${-0.01 * k} ${0.36 * k} ${0.02 * k} L ${0.33 * k} ${0.09 * k} Q 0 ${0.07 * k} ${-0.33 * k} ${0.09 * k} Z`}
						fill={TEETH}
					/>
					{gloss(0.46)}
				</g>
			);
		case 'I':
			return (
				<g>
					<path d={open(0.38, 0.2, 0.03)} fill={INK} />
					<path
						d={`M ${-0.3 * k} ${0.02 * k} L ${0.3 * k} ${0.02 * k} L ${0.27 * k} ${0.08 * k} L ${-0.27 * k} ${0.08 * k} Z`}
						fill={TEETH}
					/>
				</g>
			);
		case 'O':
			return (
				<g>
					<ellipse cx="0" cy={0.2 * k} rx={0.24 * k} ry={0.27 * k} fill={INK} />
					<ellipse cx="0" cy={0.36 * k} rx={0.13 * k} ry={0.07 * k} fill={tongue} />
					<ellipse
						cx={-0.09 * k}
						cy={0.06 * k}
						rx={0.05 * k}
						ry={0.025 * k}
						fill="#fff"
						opacity="0.35"
					/>
				</g>
			);
		case 'U':
			return (
				<g>
					<ellipse cx="0" cy={0.13 * k} rx={0.15 * k} ry={0.17 * k} fill={INK} />
					<ellipse
						cx={-0.05 * k}
						cy={0.05 * k}
						rx={0.035 * k}
						ry={0.02 * k}
						fill="#fff"
						opacity="0.35"
					/>
				</g>
			);
		case 'F':
			return (
				<g>
					<path d={open(0.34, 0.16, 0.02)} fill={INK} />
					<path
						d={`M ${-0.3 * k} ${0.01 * k} L ${0.3 * k} ${0.01 * k} L ${0.27 * k} ${0.11 * k} L ${-0.27 * k} ${0.11 * k} Z`}
						fill={TEETH}
					/>
				</g>
			);
		case 'L':
		default:
			return (
				<g>
					<path d={open(0.38, 0.34)} fill={INK} />
					<path
						d={`M ${-0.3 * k} ${0.03 * k} Q 0 0 ${0.3 * k} ${0.03 * k} L ${0.28 * k} ${0.09 * k} Q 0 ${0.07 * k} ${-0.28 * k} ${0.09 * k} Z`}
						fill={TEETH}
					/>
					<ellipse cx="0" cy={0.24 * k} rx={0.16 * k} ry={0.07 * k} fill={tongue} />
				</g>
			);
	}
}
