// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

/* Liquid pop-ups (owner, 19 Nov 2026: "more liquid — pop-ups and everything"). A pop-up grows out of the place it
   was opened from — the last press — on a spring that overshoots and settles, and on closing shrinks back into it.
   Opening: each [role="dialog"] that appears is marked `data-ff-liquid` with the press's offset from its centre
   (`--ff-ox`, `--ff-oy`), which the CSS animates from (app/globals.css, "Liquid motion"). Closing unmounts the pop-up
   at once, so a still copy of it — inert, not clickable — is kept for a moment and shrinks back the same way. No pop-up
   component needs to change for it. */

import { useEffect } from 'react';

const LEAVE_MS = 320;

export const PopupMotion = () => {
	useEffect(() => {
		if (
			typeof window !== 'undefined' &&
			typeof window.matchMedia === 'function' &&
			window.matchMedia('(prefers-reduced-motion: reduce)').matches
		)
			return;
		let press: { x: number; y: number; at: number } | null = null;
		const onPress = (e: PointerEvent) => {
			press = { x: e.clientX, y: e.clientY, at: Date.now() };
		};
		window.addEventListener('pointerdown', onPress, true);

		// the press's offset from the dialog's centre; a pop-up opened without a recent press grows from its centre
		const fromPress = (el: HTMLElement) => {
			const r = el.getBoundingClientRect();
			const recent = press && Date.now() - press.at < 1500;
			const ox = recent ? press!.x - (r.left + r.width / 2) : 0;
			const oy = recent ? press!.y - (r.top + r.height / 2) : 0;
			el.style.setProperty('--ff-ox', `${Math.round(ox)}px`);
			el.style.setProperty('--ff-oy', `${Math.round(oy)}px`);
		};
		const dialogsIn = (node: HTMLElement) =>
			node.matches('[role="dialog"]')
				? [node]
				: [...node.querySelectorAll<HTMLElement>('[role="dialog"]')];

		const observer = new MutationObserver((records) => {
			for (const record of records) {
				for (const node of record.addedNodes) {
					if (!(node instanceof HTMLElement) || node.dataset.ffLeaving) continue;
					for (const d of dialogsIn(node)) {
						if (d.dataset.ffLiquid) continue;
						fromPress(d);
						d.dataset.ffLiquid = '1';
					}
				}
				if (record.target !== document.body) continue;
				for (const node of record.removedNodes) {
					if (!(node instanceof HTMLElement) || node.dataset.ffLeaving) continue;
					if (!dialogsIn(node).length) continue;
					// keep a visual ghost of the removed node that runs the leave spring
					const clone = node.cloneNode(true) as HTMLElement;
					clone.dataset.ffLeaving = '1';
					clone.setAttribute('aria-hidden', 'true');
					clone.style.pointerEvents = 'none';
					clone.style.userSelect = 'none';
					document.body.appendChild(clone);
					setTimeout(() => {
						try {
							clone.remove();
						} catch {
							/* already removed */
						}
					}, LEAVE_MS);
				}
			}
		});

		observer.observe(document.body, { childList: true, subtree: true });
		return () => {
			window.removeEventListener('pointerdown', onPress, true);
			observer.disconnect();
		};
	}, []);

	return null;
};
