'use client';

/* The chat answer as an Open Intelligent UI widget: the model streams one interactive widget
   (css → html → js) that runs in a sandboxed frame over the answer's rows. Same props as
   OpenUIAnswer, so the chat can use either. Rendering technique adapted from Open Intelligent UI
   (github.com/CopilotKit/OpenIntelligentUI, MIT), apps/app/src/components/generative-ui/
   open-generative-ui/renderer.tsx: CSS-first preview while the markup streams, then the finished
   widget, autosized from inside the frame, with a validated follow-up bridge. */

import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { AnswerSentence } from '@components/chatPage/OpenUIAnswer';
import { uiLang } from '@lib/i18n/lang';
import {
	buildFinalDocument,
	buildPreviewDocument,
	clampHeight,
	MSG,
	processPartialHtml,
	type OIUData,
	type OIUWidget,
} from './frame';
import { SandboxFrame } from './SandboxFrame';
import { streamOIU } from './stream';
import styles from './oiu.module.css';
import { usePersonal } from '@lib/personal/usePersonal';
import { answerUiBrowserService } from '@core/services/browser/answerUi';


type Props = {
	messageId: string;
	question: string;
	rows: Record<string, unknown>[];
	fallback: ReactNode;
	onAsk?: (q: string) => void;
	title?: string;
};

const isNum = (v: unknown) => typeof v === 'number' || (typeof v === 'string' && v.trim() !== '' && !Number.isNaN(Number(v)) && !/^\d{4}-\d{2}/.test(v));

/** A pivoted answer (one text column, then one numeric column per name, e.g. per counterparty) back to long rows:
 *  { product, name, value }, without the empty cells, so it can be drawn as bars per group instead of a wide table. */
export function longForm(rows: Record<string, unknown>[]): Record<string, unknown>[] {
	if (rows.length < 1 || rows.length > 20) return rows;
	const cols = Object.keys(rows[0]);
	const nums = cols.filter((c) => rows.every((r) => r[c] == null || isNum(r[c])));
	const texts = cols.filter((c) => !nums.includes(c));
	// pivoted columns are names (spaces or capitals), not measures such as revenue_usd
	const named = nums.filter((c) => /\s|[A-Z]/.test(c));
	if (texts.length !== 1 || named.length < 3 || named.length !== nums.length) return rows;
	const key = texts[0];
	return rows.flatMap((r) =>
		named
			.filter((c) => r[c] != null && Number(r[c]) !== 0)
			.map((c) => ({ [key]: r[key], name: c.replace(/_+/g, ' ').trim(), value: Number(r[c]) })),
	);
}

export type View = 'ai' | 'bars' | 'diverging' | 'line' | 'donut' | 'kpis' | 'table';
type ViewOption = { key: View; label: string; ok: boolean; why?: string; widget?: OIUWidget };

const isDate = (v: unknown) => typeof v === 'string' && /^\d{4}-\d{2}(-\d{2})?/.test(v);

type Shape = {
	rows: Record<string, unknown>[];
	cols: string[];
	dates: string[];
	nums: string[];
	cats: string[];
	value?: string;
};

/* The chart kit's widgets (frame.ts, ECL.ui), each with the shape of data it fits; the answer offers only the widgets
   that fit its rows (owner, 20 Nov 2026: the chart options are dynamic and come from the widgets). A widget added to
   the kit is offered by adding it here. */
const WIDGETS: { key: Exclude<View, 'ai'>; label: string; js: (d: Shape) => string | null }[] = [
	{
		key: 'bars',
		label: 'Bars',
		js: ({ rows, cats, value }) => {
			if (!value || !cats.length || rows.length > 60) return null;
			if (rows.some((r) => Number(r[value]) < 0)) return null; // signed amounts read better as diverging bars
			let o: Record<string, unknown> = { label: cats[0], value, sort: 'desc', limit: 60 };
			if (cats.length >= 2) {
				const n = (c: string) => new Set(rows.map((r) => String(r[c]))).size;
				const [g, l] = n(cats[0]) <= n(cats[1]) ? [cats[0], cats[1]] : [cats[1], cats[0]];
				o = { label: l, value, group: g, sort: 'desc' };
			}
			return `ECL.ui.bars('#v', ${JSON.stringify(o)})`;
		},
	},
	{
		key: 'diverging',
		label: 'Gains and losses',
		js: ({ rows, cats, value }) =>
			value && cats.length && rows.length <= 30 && rows.some((r) => Number(r[value]) < 0) && rows.some((r) => Number(r[value]) > 0)
				? `ECL.ui.diverging('#v', ${JSON.stringify({ label: cats[0], value, sort: 'desc', limit: 30 })})`
				: null,
	},
	{
		key: 'line',
		label: 'Line',
		js: ({ rows, dates, nums }) =>
			dates.length && nums.length && rows.length >= 3
				? `ECL.ui.line('#v', ${JSON.stringify({ x: dates[0], y: nums.slice(0, 3), area: false })})`
				: null,
	},
	{
		key: 'donut',
		label: 'Donut',
		js: ({ rows, cats, value }) =>
			value && cats.length === 1 && rows.length >= 2 && rows.length <= 8 && rows.every((r) => r[value] == null || Number(r[value]) >= 0)
				? `ECL.ui.donut('#v', ${JSON.stringify({ label: cats[0], value })})`
				: null,
	},
	{
		key: 'kpis',
		label: 'Key figures',
		js: ({ rows, nums }) =>
			rows.length <= 2 && nums.length >= 2 && nums.length <= 6
				? `ECL.ui.kpis('#v', ${JSON.stringify(nums.map((c) => ({ column: c })))})`
				: null,
	},
	{ key: 'table', label: 'Table', js: ({ cols }) => (cols.length ? `ECL.ui.table('#v', ${JSON.stringify({ columns: cols })})` : null) },
];

/** The views a reader may switch to: the AI view (the model's own widget) and every widget of the kit that fits the
 *  shape of the rows. A widget that does not fit is not offered. */
export function viewOptions(rows: Record<string, unknown>[]): ViewOption[] {
	const cols = rows.length ? Object.keys(rows[0]) : [];
	const dates = cols.filter((c) => rows.every((r) => r[c] == null || isDate(r[c])));
	const nums = cols.filter((c) => !dates.includes(c) && rows.every((r) => r[c] == null || isNum(r[c])));
	const cats = cols.filter((c) => !nums.includes(c) && !dates.includes(c));
	const shape: Shape = { rows, cols, dates, nums, cats, value: nums[0] };
	const one = (js: string): OIUWidget => ({
		initialHeight: 320,
		placeholderMessages: [],
		css: '#v{margin-top:4px}',
		html: '<div id="v"></div><p id="status" role="status"></p>',
		jsFunctions: '',
		jsExpressions: [js],
	});
	const opts: ViewOption[] = [{ key: 'ai', label: 'AI view', ok: true }];
	for (const w of WIDGETS) {
		const js = rows.length ? w.js(shape) : null;
		if (js) opts.push({ key: w.key, label: w.label, ok: true, widget: one(js) });
	}
	return opts;
}

export const OIUAnswer = ({ messageId, question, rows: given, fallback, onAsk, title }: Props) => {
	const rows = useMemo(() => longForm(given), [given]);
	if (rows.length === 1) return <AnswerSentence row={rows[0]} title={title ?? ''} />;
	if (!rows.length) return <>{fallback}</>;
	return <OIUAnswerWidget messageId={messageId} question={question} rows={rows} fallback={fallback} onAsk={onAsk} />;
};

type Draft = { initialHeight: string; placeholderMessages: string; css: string; html: string; cssDone: boolean };
const EMPTY: Draft = { initialHeight: '', placeholderMessages: '', css: '', html: '', cssDone: false };
const FLUSH_MS = 300;

function OIUAnswerWidget({ messageId, question, rows, fallback, onAsk }: Omit<Props, 'title'>) {
	const [phase, setPhase] = useState<'checking' | 'streaming' | 'ok' | 'failed'>('checking');
	const [draft, setDraft] = useState<Draft>(EMPTY);
	const [widget, setWidget] = useState<OIUWidget | null>(null);
	const [note, setNote] = useState<string | null>(null);
	const [problem, setProblem] = useState<string | null>(null);
	const [finalReady, setFinalReady] = useState(false);
	const [previewHeight, setPreviewHeight] = useState<number | null>(null);
	const [finalHeight, setFinalHeight] = useState<number | null>(null);
	const [tick, setTick] = useState(0);

	const previewRef = useRef<HTMLIFrameElement>(null);
	const finalRef = useRef<HTMLIFrameElement>(null);
	const previewLoaded = useRef(false);
	const input = useRef({ question, rows });
	const askRef = useRef(onAsk);
	useEffect(() => {
		input.current = { question, rows };
		askRef.current = onAsk;
	});

	// amounts are shown in the reader's display currency (Personalization)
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

	// stored widget first; otherwise the model writes it while we show it
	useEffect(() => {
		const ctrl = new AbortController();
		const live: Draft = { ...EMPTY };
		let timer: ReturnType<typeof setTimeout> | null = null;
		const flush = () => {
			timer = null;
			setDraft({ ...live });
		};
		const later = () => {
			if (!timer) timer = setTimeout(flush, FLUSH_MS);
		};
		const { question: q, rows: r } = input.current;
		answerUiBrowserService.getOiuAnswer(messageId, ctrl.signal)
			.then(async (res) => {
				const d = res.ok ? ((await res.json()) as { widget: OIUWidget | null }) : null;
				if (d?.widget) {
					setWidget(d.widget);
					setPhase('ok');
					return;
				}
				setPhase('streaming');
				await streamOIU(
					{ question: q || 'Show the answer', message_id: messageId, rows: r.slice(0, 200), lang: uiLang() },
					(e) => {
						if (e.t === 'part') {
							if (e.name in live) (live as Record<string, unknown>)[e.name] = String((live as Record<string, unknown>)[e.name] ?? '') + e.d;
							later();
						} else if (e.t === 'partEnd' && e.name === 'css') {
							live.cssDone = true;
							if (timer) clearTimeout(timer);
							flush();
						} else if (e.t === 'retry') {
							Object.assign(live, EMPTY);
							if (timer) clearTimeout(timer);
							flush();
							setNote('Refining the widget…');
						} else if (e.t === 'done') {
							if (timer) clearTimeout(timer);
							setWidget(e.widget);
							setNote(null);
							setPhase('ok');
						} else if (e.t === 'error') {
							setPhase('failed');
						}
					},
					ctrl.signal,
				);
			})
			.catch(() => {
				if (!ctrl.signal.aborted) setPhase('failed');
			});
		return () => {
			ctrl.abort();
			if (timer) clearTimeout(timer);
		};
	}, [messageId]);

	// the frames talk back: height, follow-up questions (finished widget only), readiness, errors
	useEffect(() => {
		const onMessage = (e: MessageEvent) => {
			const fromFinal = !!finalRef.current && e.source === finalRef.current.contentWindow;
			const fromPreview = !!previewRef.current && e.source === previewRef.current.contentWindow;
			if (!fromFinal && !fromPreview) return;
			const m = e.data as { type?: unknown; height?: unknown; text?: unknown; message?: unknown } | null;
			if (!m || typeof m !== 'object' || typeof m.type !== 'string') return;
			if (m.type === MSG.height) {
				const h = clampHeight(m.height);
				if (h != null) (fromFinal ? setFinalHeight : setPreviewHeight)(h);
			} else if (fromFinal && m.type === MSG.ready) {
				setFinalReady(true);
			} else if (fromFinal && m.type === MSG.error) {
				setProblem('Part of this widget could not run.');
				setFinalReady(true);
			} else if (fromFinal && m.type === MSG.prompt && typeof m.text === 'string') {
				const text = m.text.replace(/[\u0000-\u001f\u007f]/g, ' ').trim();
				if (text && text.length <= 300) askRef.current?.(text);
			}
		};
		window.addEventListener('message', onMessage);
		return () => window.removeEventListener('message', onMessage);
	}, []);

	// the finished widget shows once it says it is ready (or after a moment, whatever happens)
	useEffect(() => {
		if (!widget) return;
		const t = setTimeout(() => setFinalReady(true), 5000);
		return () => clearTimeout(t);
	}, [widget]);

	// streamed markup goes into the preview frame
	useEffect(() => {
		const win = previewRef.current?.contentWindow;
		if (!win || !previewLoaded.current || !draft.html) return;
		win.postMessage({ type: MSG.preview, body: processPartialHtml(draft.html) }, '*');
	}, [draft.html, tick]);

	const previewDoc = useMemo(() => (draft.cssDone ? buildPreviewDocument(draft.css, data) : ''), [draft.cssDone, draft.css, data]);
	const finalDoc = useMemo(() => (widget ? buildFinalDocument(widget, data) : ''), [widget, data]);
	const placeholders = (widget?.placeholderMessages.length ? widget.placeholderMessages : draft.placeholderMessages.split('\n'))
		.map((s) => s.trim())
		.filter(Boolean);
	const initial = widget?.initialHeight ?? (Number(draft.initialHeight.trim()) || 280);

	if (phase === 'failed') return <>{fallback}</>;

	const showPreview = !!previewDoc && !finalReady;
	const writing = phase === 'streaming' || (!!widget && !finalReady);

	if (!showPreview && !widget) {
		return (
			<div className="ff-openui-loading">
				<span>
					<span className="ff-openui-dot" /> {note ?? placeholders[0] ?? 'Writing an interactive answer…'}
				</span>
				<div className="ff-openui-fallback">{fallback}</div>
			</div>
		);
	}

	return (
		<div className={styles.wrap}>
			<div className={styles.head}>
				{writing && (
					<span className={styles.writing}>
						<span className={styles.pulse} /> {note ?? placeholders[placeholders.length - 1] ?? 'Writing the view…'}
					</span>
				)}
			</div>
			<div className={styles.stage} style={{ minHeight: showPreview ? (previewHeight ?? initial) : undefined }}>
				{showPreview && (
					<SandboxFrame
						ref={previewRef}
						title="Answer widget preview"
						className={styles.frame}
						doc={previewDoc}
						style={{ height: previewHeight ?? initial }}
						onWritten={() => {
							previewLoaded.current = true;
							setTick((n) => n + 1);
						}}
					/>
				)}
				{widget && (
					<SandboxFrame
						ref={finalRef}
						title="Answer widget"
						className={`${styles.frame} ${finalReady ? '' : styles.hidden}`}
						doc={finalDoc}
						style={{ height: finalHeight ?? initial }}
					/>
				)}
			</div>
			{problem && <p className={styles.error}>{problem}</p>}
		</div>
	);
}
