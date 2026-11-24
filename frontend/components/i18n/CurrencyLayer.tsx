'use client';

/* The currency layer (English): every "$…" amount the app shows — figures, tooltips, the agent's
   explanations — is written in the reader's display currency, converted at the stated rate
   (lib/money.ts). Code, inputs, editors and user-written content ([data-no-money]) stay as they are.
   In Arabic the Arabic layer does the same while it writes the figures in Arabic. */

import { useEffect } from 'react';
import { convertDollars, type Money } from '@/lib/money';
import { loadPersonal } from '@/lib/personal/usePersonal';

const SKIP = new Set(['SCRIPT', 'STYLE', 'CODE', 'PRE', 'TEXTAREA', 'INPUT', 'NOSCRIPT']);
const ATTRS = ['title', 'aria-label'] as const;

export function CurrencyLayer() {
	useEffect(() => {
		const html = document.documentElement;
		const done = new WeakMap<Node, string>();
		let money: Money | null = null;
		let observer: MutationObserver | null = null;
		let disposed = false;
		const skip = (el: Element | null) => !el || SKIP.has(el.tagName) || !!el.closest('[data-no-money], [contenteditable="true"], pre, code, textarea');

		const doText = (n: Text) => {
			if (!money || skip(n.parentElement)) return;
			const v = n.nodeValue ?? '';
			if (done.get(n) === v || !v.includes('$')) return;
			const out = convertDollars(v, money);
			done.set(n, out);
			if (out !== v) n.nodeValue = out;
		};
		const doAttrs = (el: Element) => {
			if (!money || skip(el)) return;
			for (const a of ATTRS) {
				const v = el.getAttribute(a);
				if (v && v.includes('$')) el.setAttribute(a, convertDollars(v, money));
			}
		};
		const walk = (root: Node) => {
			if (root.nodeType === Node.TEXT_NODE) return doText(root as Text);
			if (root.nodeType !== Node.ELEMENT_NODE) return;
			doAttrs(root as Element);
			const tw = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
			for (let n = tw.nextNode(); n; n = tw.nextNode()) {
				if (n.nodeType === Node.TEXT_NODE) doText(n as Text);
				else doAttrs(n as Element);
			}
		};
		const reveal = () => html.classList.remove('i18n-pending');
		const fallback = setTimeout(reveal, 1500);

		loadPersonal().then((p) => {
			if (disposed) return;
			money = p?.money ?? null;
			if (money && money.currency !== 'USD') {
				walk(document.body);
				observer = new MutationObserver((muts) => {
					for (const m of muts) {
						if (m.type === 'characterData') doText(m.target as Text);
						else if (m.type === 'attributes') doAttrs(m.target as Element);
						else m.addedNodes.forEach(walk);
					}
				});
				observer.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: [...ATTRS] });
			}
			clearTimeout(fallback);
			reveal();
		});
		return () => {
			disposed = true;
			observer?.disconnect();
			clearTimeout(fallback);
		};
	}, []);
	return null;
}
