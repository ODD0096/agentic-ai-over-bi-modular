'use client';

/* THE pop-up of every card or tile that opens large (CLAUDE.md hard rule "Cards and tiles open in the middle"): a
   centered glass panel, never a side drawer. Title, a short headline, the figures it rests on (chips, and a chart or
   table when the card has one: a table sits on top across the full width), "AI Insights" (numbered findings with
   severity or verification), "Recommended actions" (by owner), and the actions (the first one lime). Every figure
   in it is one the card already holds; nothing is written for the pop-up. */

import Link from 'next/link';
import { useEffect, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import E from '@/components/eclRiskPage/eclRisk.module.css';
import M from './insightModal.module.css';

export type ModalFinding = {
	title?: string;
	text: string;
	tag?: string;
	/** 'ok': a verified fact, shown as a quiet green check and its word (no badge) */
	tone?: 'high' | 'medium' | 'low' | 'ok';
};
/** `accent`: the one recommended option, the pop-up's single use of the accent */
export type ModalAction = { owner?: string; text: string; accent?: boolean };
export type ModalButton = {
	label: string;
	href?: string;
	onClick?: () => void;
	external?: boolean;
};

export function InsightModal({
	eyebrow,
	title,
	headline,
	figures = [],
	visual,
	table = false,
	insights,
	actions = [],
	actionsTitle = 'Recommended actions',
	buttons = [],
	below,
	onClose,
}: {
	eyebrow?: string;
	title: string;
	headline?: string;
	figures?: { label: string; value: ReactNode }[];
	/** the card's own chart or table */
	visual?: ReactNode;
	/** the visual is a table: on top across the full width */
	table?: boolean;
	insights: ModalFinding[];
	actions?: ModalAction[];
	actionsTitle?: string;
	buttons?: ModalButton[];
	/** e.g. the evidence list, under the grid */
	below?: ReactNode;
	onClose: () => void;
}) {
	useEffect(() => {
		const key = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
		window.addEventListener('keydown', key);
		return () => window.removeEventListener('keydown', key);
	}, [onClose]);
	const btn = (b: ModalButton, i: number) => {
		const cls = i === 0 ? E.limeBtn : E.ghostBtn;
		if (b.href)
			return b.external ? (
				<a key={b.label} className={cls} href={b.href}>
					{b.label}
				</a>
			) : (
				<Link key={b.label} className={cls} href={b.href} scroll={false} onClick={onClose}>
					{b.label}
				</Link>
			);
		return (
			<button key={b.label} type="button" className={cls} onClick={b.onClick}>
				{b.label}
			</button>
		);
	};
	return createPortal(
		<div className={`${E.portalRoot} ${E.glassLook}`}>
			<div
				className={E.overlay}
				role="dialog"
				aria-modal="true"
				aria-label={title}
				onClick={onClose}
			>
				<div className={E.modal} onClick={(e) => e.stopPropagation()}>
					<button type="button" className={E.close} onClick={onClose} aria-label="Close">
						×
					</button>
					{eyebrow ? (
						<p className={E.modalEyebrow} data-no-translate>
							{eyebrow}
						</p>
					) : null}
					<h2 className={E.modalTitle} data-no-translate>
						{title}
					</h2>
					{headline ? (
						<div className={E.headline} data-no-translate>
							<p>{headline}</p>
						</div>
					) : null}
					<div className={table ? `${E.modalGrid} ${E.modalTable}` : E.modalGrid}>
						<div className={E.modalLeft}>
							{visual ? (
								<div className={E.modalChart} data-no-translate>
									{visual}
								</div>
							) : null}
							{figures.length ? (
								<div className={E.modalKpis} data-no-translate>
									{figures.map((f) => (
										<div key={f.label}>
											<span>{f.label}</span>
											<b>{f.value}</b>
										</div>
									))}
								</div>
							) : null}
						</div>
						<div className={E.modalCol}>
							<h3 className={E.modalH}>AI Insights</h3>
							<ol className={E.findings} data-no-translate>
								{insights.map((f, n) => (
									<li key={`${n}-${f.text.slice(0, 20)}`}>
										<span className={E.findNo}>
											{String(n + 1).padStart(2, '0')}
										</span>
										<div>
											{f.title || f.tag ? (
												<div className={E.findHead}>
													{f.title ? <b>{f.title}</b> : null}
													{f.tag && f.tone === 'ok' ? (
														<span className={M.ok}>
															<svg
																viewBox="0 0 16 16"
																width="12"
																height="12"
																aria-hidden="true"
															>
																<path
																	d="M3.5 8.5l3 3 6-7"
																	fill="none"
																	stroke="currentColor"
																	strokeWidth="1.8"
																	strokeLinecap="round"
																	strokeLinejoin="round"
																/>
															</svg>
															{f.tag}
														</span>
													) : f.tag ? (
														<span
															className={`${E[`sev_${f.tone ?? 'medium'}`]} ${M.tag}`}
														>
															{f.tag}
														</span>
													) : null}
												</div>
											) : null}
											{f.text ? <p>{f.text}</p> : null}
										</div>
									</li>
								))}
							</ol>
						</div>
						<div className={E.modalCol}>
							{actions.length ? (
								<>
									<h3 className={E.modalH}>{actionsTitle}</h3>
									<ul className={E.actions} data-no-translate>
										{actions.map((a) => (
											<li key={a.text}>
												{a.owner ? (
													<span
														className={`${E.owner} ${M.owner} ${a.accent ? M.ownerAccent : ''}`}
													>
														{a.owner}
													</span>
												) : null}
												<p>{a.text}</p>
											</li>
										))}
									</ul>
								</>
							) : null}
							{buttons.length ? (
								<div className={E.modalActions}>{buttons.map(btn)}</div>
							) : null}
						</div>
					</div>
					{below}
				</div>
			</div>
		</div>,
		document.body,
	);
}
