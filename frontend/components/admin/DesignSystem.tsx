'use client';

/* Admin → Design system (owner, 18 Nov 2026: "a tab where I can see the design system elements"): the elements the
   screens are built from, drawn with the same classes and tokens the screens use, so what is shown here is what the
   app shows. Colours and sizes are read live from the CSS tokens (app/globals.css). Figures on this page are samples
   of the components, labelled as such; they are no organisation's data. The rules: CLAUDE.md and
   .claude/skills/frontier-design-system. */

import { useEffect, useState } from 'react';
import { DotNumber } from '@/components/home/DotNumber';
import h$ from '@/components/home/home.module.css';
import { PageHeader } from '@/components/work/ui';
import ws from '@/components/work/workspaces.module.css';
import mb from '@/components/work/morningBrief.module.css';
import styles from './admin.module.css';
import d from './designSystem.module.css';

const COLOURS: [string, string][] = [
	['--ff-accent', 'The one accent: the current item, ✦ Analyse, the lead column'],
	['--ff-title', 'Titles and ink'],
	['--ff-fg', 'Body text'],
	['--ff-fg-muted', 'Secondary text'],
	['--ff-surface', 'Glass surface'],
	['--ff-border', 'Hairlines'],
];
const SERIES = Array.from({ length: 8 }, (_, i) => `--ff-series-${i + 1}`);
const FRAME: [string, string][] = [
	['--ff-zoom', 'The native scale on a desktop (toggle bar and profile picture keep 100%)'],
	['--ff-page-top', 'Distance from the top bar to the first heading'],
	['--ff-page-x', 'Distance to the nav rail and the window edge'],
	['--ff-page-max', 'Maximum width of a page'],
	['--ios-spring', 'The spring every movement uses'],
];

const TOKENS = [...COLOURS.map((c) => c[0]), ...SERIES, ...FRAME.map((f) => f[0])];

/** The tokens' live values, read from the page. */
function useTokens() {
	const [v, setV] = useState<Record<string, string>>({});
	useEffect(() => {
		const cs = getComputedStyle(document.body);
		setV(Object.fromEntries(TOKENS.map((n) => [n, cs.getPropertyValue(n).trim()])));
	}, []);
	return v;
}

function Section({
	id,
	title,
	sub,
	children,
}: {
	id: string;
	title: string;
	sub: string;
	children: React.ReactNode;
}) {
	return (
		<section className={d.section} aria-labelledby={id}>
			<div className={d.sectionHead}>
				<h2 id={id} className={d.h2}>
					{title}
				</h2>
				<p className={d.sub}>{sub}</p>
			</div>
			{children}
		</section>
	);
}

export function DesignSystem() {
	const tok = useTokens();
	const [open, setOpen] = useState(true);
	return (
		<div className={styles.page}>
			<PageHeader
				title="Design system"
				sub="The elements every screen is built from, drawn with the app's own classes and tokens. Hover them: something always happens. Figures here are samples of the components, not data."
			/>
			<nav className={d.toc} aria-label="Sections">
				{[
					'Colours',
					'Scale and frame',
					'Type',
					'Buttons and pills',
					'Figures',
					'Surfaces',
					'Workspaces',
					'Motion',
				].map((t) => (
					<a key={t} href={`#ds-${t.toLowerCase().replace(/\W+/g, '-')}`}>
						{t}
					</a>
				))}
			</nav>

			<Section
				id="ds-colours"
				title="Colours"
				sub="Ink carries the data; one accent marks one thing."
			>
				<ul className={d.swatches}>
					{COLOURS.map(([n, what]) => (
						<li key={n}>
							<span className={d.swatch} style={{ background: `var(${n})` }} />
							<b>{n}</b>
							<span>{what}</span>
							<code>{tok[n] || '—'}</code>
						</li>
					))}
				</ul>
				<p className={d.label}>Chart series, in order</p>
				<div className={d.series}>
					{SERIES.map((n) => (
						<span
							key={n}
							title={`${n} ${tok[n] ?? ''}`}
							style={{ background: `var(${n})` }}
						/>
					))}
				</div>
				<p className={d.label}>Stages and status</p>
				<div className={`${h$.page} ${d.row}`}>
					{(['done', 'current', 'blocked', 'todo'] as const).map((k) => (
						<span key={k} className={d.stage}>
							<i className={ws[`seg_${k}`]} />
							{
								{
									done: 'Done',
									current: 'In progress',
									blocked: 'Blocked',
									todo: 'Not started',
								}[k]
							}
						</span>
					))}
				</div>
			</Section>

			<Section
				id="ds-scale-and-frame"
				title="Scale and frame"
				sub="One page frame: the same distance to the top bar and the screen edges on every screen."
			>
				<ul className={d.tokens}>
					{FRAME.map(([n, what]) => (
						<li key={n}>
							<code>{n}</code>
							<span>{what}</span>
							<b>{tok[n] || '—'}</b>
						</li>
					))}
				</ul>
			</Section>

			<Section
				id="ds-type"
				title="Type"
				sub="Large uppercase dashboard titles; titles in bold ink; one short line under a figure."
			>
				<div className={d.type}>
					<span className={d.display}>Executive overview</span>
					<span className={h$.colTitle}>Column title</span>
					<span className={h$.cardTitle}>Card title</span>
					<p className={h$.body}>
						Body text: plain business language, line-height 1.55, airy and never packed.
					</p>
					<p className={h$.muted}>
						Muted text for what something is of, or when it was read.
					</p>
				</div>
			</Section>

			<Section
				id="ds-buttons-and-pills"
				title="Buttons and pills"
				sub="The main action is ink; ✦ Analyse is the accent; text on the accent is ink."
			>
				<div className={d.row}>
					<button type="button" className={d.ink}>
						Main action
					</button>
					<button type="button" className={d.accent}>
						✦ Analyse
					</button>
					<button type="button" className={h$.glassBtn}>
						Glass button
					</button>
					<button type="button" className={h$.roundBtn} aria-label="Round button">
						↗
					</button>
				</div>
				<div className={d.row}>
					<span className={`${ws.status} ${ws.stActive}`}>In progress</span>
					<span className={`${ws.status} ${ws.stBlocked}`}>Blocked</span>
					<span className={`${ws.status} ${ws.stDone}`}>Done</span>
					<span className={`${ws.status} ${ws.stWaiting}`}>Waiting</span>
					<span className={mb.kind} data-kind="decide">
						Decide
					</span>
					<span className={mb.kind} data-kind="risk">
						Risk
					</span>
					<span className={mb.kind} data-kind="changed">
						Changed
					</span>
				</div>
			</Section>

			<Section
				id="ds-figures"
				title="Figures"
				sub="A figure shown as a statistic is drawn in dots; numbers inside a sentence stay text."
			>
				<div className={`${h$.page} ${d.stage2}`}>
					<div className={d.row}>
						<span className={d.kpi}>
							<span className={d.kpiLabel}>Sample KPI</span>
							<DotNumber value="1,284" size={28} />
							<span className={d.kpiSub}>one short sub-line</span>
						</span>
						<span className={d.kpi}>
							<span className={d.kpiLabel}>Sample change</span>
							<DotNumber value="+4.2%" size={28} />
							<span className={d.kpiSub}>green or red by meaning</span>
						</span>
						<span className={d.kpi}>
							<span className={d.kpiLabel}>Sample count</span>
							<DotNumber value="7" size={28} />
							<span className={d.kpiSub}>open items</span>
						</span>
					</div>
				</div>
			</Section>

			<Section
				id="ds-surfaces"
				title="Surfaces"
				sub="Frosted glass cards on a soft grey ground; they rise under the pointer."
			>
				<div className={`${h$.page} ${d.stage2}`}>
					<div className={`${h$.col} ${d.cards}`}>
						<div className={h$.card}>
							<span className={h$.cardTitle}>Glass card</span>
							<p className={h$.muted}>Hover me: I rise 2px and my shadow deepens.</p>
						</div>
						<div className={`${h$.hero} ${h$.heroCalm}`}>
							<span className={h$.heroText}>Hero</span>
							<span className={h$.heroSub}>The lead card of a column</span>
						</div>
						<div className={h$.card}>
							<span className={h$.cardTitle}>Inner pills</span>
							<span className={h$.well}>A raised row inside a card</span>
						</div>
					</div>
				</div>
			</Section>

			<Section
				id="ds-workspaces"
				title="Workspaces"
				sub="A project as one block: the coloured stage bar, gate marks, status and the current step."
			>
				<div className={`${h$.page} ${d.stage2}`}>
					<div className={`${ws.section} ${d.narrow}`}>
						<ul className={ws.legend} aria-label="What the colours mean">
							<li>
								<i className={ws.seg_done} /> Done
							</li>
							<li>
								<i className={ws.seg_current} /> In progress
							</li>
							<li>
								<i className={ws.seg_blocked} /> Blocked
							</li>
							<li>
								<i className={ws.seg_todo} /> Not started
							</li>
						</ul>
						{(
							[
								[
									'Sample · annual budget',
									['done', 'done', 'current', 'todo'],
									ws.stActive,
									'In progress',
									'Submission review · FP&A Analyst',
								],
								[
									'Sample · interval close',
									['done', 'done', 'blocked', 'todo'],
									ws.stBlocked,
									'Blocked',
									'Accept actuals · Financial Controller',
								],
							] as const
						).map(([title, segs, cls, word, line]) => (
							<a key={title} href="#ds-workspaces" className={ws.block}>
								<span className={ws.head}>
									<b>{title}</b>
									<span className={`${ws.status} ${cls}`}>{word}</span>
								</span>
								<span className={ws.bar}>
									{segs.map((sg, i) => (
										<span key={i} className={ws.step}>
											<span className={`${ws.seg} ${ws[`seg_${sg}`]}`} />
											{i === 1 ? (
												<span
													className={`${ws.gate} ${sg === 'blocked' ? ws.gateBlocked : ''}`}
												>
													G1
												</span>
											) : null}
										</span>
									))}
								</span>
								<span className={word === 'Blocked' ? ws.lineBlocked : ws.line}>
									{line}
								</span>
							</a>
						))}
					</div>
				</div>
			</Section>

			<Section
				id="ds-motion"
				title="Motion"
				sub="Liquid: secondary controls appear on hover on a spring; lists fold open and shut; nothing jumps."
			>
				<div className={`${h$.page} ${d.stage2}`}>
					<div className={d.row}>
						<div className={`${h$.card} ${mb.card} ${d.demo}`}>
							<span className={h$.cardTitle}>Liquid reveal</span>
							<p className={h$.muted}>
								Hover this card: a frosted pill rises out of a blur.
							</p>
							<div className={mb.reveal}>
								<div>
									<a href="#ds-motion" className={mb.editPrompt}>
										Edit the prompt
									</a>
								</div>
							</div>
						</div>
						<div className={`${h$.taskTab} ${open ? '' : h$.taskTabShut} ${d.demo}`}>
							<div className={h$.taskTabHead}>
								<button
									type="button"
									className={h$.taskTabToggle}
									aria-expanded={open}
									onClick={() => setOpen((x) => !x)}
								>
									<span className={h$.taskTabChev} aria-hidden="true">
										⌄
									</span>
									Folding tab
								</button>
							</div>
							<div className={h$.taskTabBody}>
								<div className={h$.taskTabInner}>
									<div className={h$.card}>
										<span className={h$.cardTitle}>A task card</span>
									</div>
									<div className={h$.card}>
										<span className={h$.cardTitle}>Another task card</span>
									</div>
								</div>
							</div>
						</div>
					</div>
				</div>
			</Section>
		</div>
	);
}
