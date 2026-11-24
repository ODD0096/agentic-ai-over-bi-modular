'use client';

/* One ready-made chart (bars, line, donut or table) over an answer's rows, drawn in the same sandboxed frame and with
   the same chart code as the interactive answers, so it looks the same whichever visuals the reader uses. */

import { useEffect, useMemo, useRef, useState } from 'react';
import { uiLang } from '@/lib/i18n/lang';
import { usePersonal } from '@/lib/personal/usePersonal';
import { buildFinalDocument, clampHeight, MSG, type OIUData, type OIUWidget } from './frame';
import { SandboxFrame } from './SandboxFrame';
import styles from './oiu.module.css';

export function ChartView({ widget, rows, question }: { widget: OIUWidget; rows: Record<string, unknown>[]; question: string }) {
	const ref = useRef<HTMLIFrameElement>(null);
	const [height, setHeight] = useState<number>(widget.initialHeight);
	const money = usePersonal()?.money;
	const data = useMemo<OIUData>(
		() => ({
			rows,
			columns: rows[0] ? Object.keys(rows[0]) : [],
			lang: uiLang(),
			theme: typeof document !== 'undefined' && document.documentElement.dataset.theme === 'light' ? 'light' : 'dark',
			palette: typeof document !== 'undefined' ? document.documentElement.dataset.palette : undefined,
			question,
			money: money ? { currency: money.currency, rate: money.rate, symbol: money.symbol } : undefined,
		}),
		[rows, question, money],
	);
	const doc = useMemo(() => buildFinalDocument(widget, data), [widget, data]);
	useEffect(() => {
		const onMessage = (e: MessageEvent) => {
			if (!ref.current || e.source !== ref.current.contentWindow) return;
			const m = e.data as { type?: unknown; height?: unknown } | null;
			if (m && m.type === MSG.height) {
				const h = clampHeight(m.height);
				if (h != null) setHeight(h);
			}
		};
		window.addEventListener('message', onMessage);
		return () => window.removeEventListener('message', onMessage);
	}, []);
	return (
		<SandboxFrame ref={ref} title="Answer chart" className={styles.frame} doc={doc} style={{ height }} />
	);
}
