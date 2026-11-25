'use client';

import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { OpenUIPage, type ToolMap } from '@components/openui/OpenUIPage';
import { fmtValue } from '@components/openui/renderers';
import { streamOpenUI, type AppliedMemory } from '@lib/openui/stream';
import { deltaColor, isChange } from '@lib/deltaTone';
import { usePersonal } from '@lib/personal/usePersonal';
import { OIUAnswer, longForm, viewOptions, type View } from '@components/chatPage/oiu/OIUAnswer';
import { ChartView } from '@components/chatPage/oiu/ChartView';
import oiuStyles from '@components/chatPage/oiu/oiu.module.css';
import { answerUiBrowserService } from '@core/services/browser/answerUi';


/** Rows of the first ```chart / ```chart-carousel fence in an answer. */
export function chartRows(content: string): Record<string, unknown>[] | null {
	const m = /```(chart|chart-carousel)\s*\n([\s\S]*?)```/.exec(content);
	if (!m) return null;
	try {
		const spec = JSON.parse(m[2]);
		const data = m[1] === 'chart' ? spec.data : spec.charts?.[0]?.data;
		return Array.isArray(data) && data.length ? data : null;
	} catch {
		return null;
	}
}

/** The chart title of the first chart fence, for the answer sentence. */
function chartTitle(content: string): string {
	const m = /```(chart|chart-carousel)\s*\n([\s\S]*?)```/.exec(content);
	try {
		const spec = m ? JSON.parse(m[2]) : null;
		return String((m?.[1] === 'chart' ? spec?.title : spec?.charts?.[0]?.title) ?? '');
	} catch {
		return '';
	}
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
// 2026-11-30 and 2026-11-30T00:00:00.000 both read 30 Nov 2026 (the time of a month-end snapshot says nothing)
const readableDates = (t: string) =>
	t.replace(/(\d{4})-(\d{2})-(\d{2})(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?Z?)?/g, (_, y, mo, d) => `${Number(d)} ${MONTHS[Number(mo) - 1]} ${y}`);
const human = (c: string) => c.replace(/_/g, ' ').replace(/\b(ecl|ead|pd|lgd)\b/gi, (w) => w.toUpperCase());
const formatOf = (col: string) =>
	/share|ratio|rate|pct|percent|coverage/i.test(col)
		? 'percent'
		: /ecl|exposure|ead|balance|outstanding|amount|limit|movement|value/i.test(col) && !/count|accounts|number/i.test(col)
			? 'money'
			: 'number';

/** A figure of a one-row answer; a difference shows its sign and reads green, red or black. */
function Figure({ col, value, context }: { col: string; value: unknown; context?: string }) {
	const n = Number(value);
	const change = isChange(col) || isChange(context);
	const text = fmtValue(change && Number.isFinite(n) ? Math.abs(n) : value, formatOf(col));
	if (!change || !Number.isFinite(n)) return <b>{text}</b>;
	return <b style={{ color: deltaColor(n, `${col} ${context ?? ''}`) }}>{n > 0 ? `+${text}` : n < 0 ? `−${text}` : text}</b>;
}

/** A one-row answer reads best as a sentence with its figures in it; no page needed. */
export function AnswerSentence({ row, title }: { row: Record<string, unknown>; title: string }) {
	const cols = Object.keys(row);
	const nums = cols.filter((c) => typeof row[c] === 'number' || (typeof row[c] === 'string' && row[c] !== '' && !isNaN(Number(row[c]))));
	const texts = cols.filter((c) => !nums.includes(c));
	const subject = readableDates(title || human(nums[0] ?? 'Answer'));
	return (
		<div className="ff-sentence">
			{nums.length === 1 ? (
				<p>
					{subject} <span className="ff-sentence-is">is</span> <Figure col={nums[0]} value={row[nums[0]]} context={title} />
					{texts.length ? <span className="ff-sentence-ctx"> ({texts.map((c) => `${human(c)}: ${readableDates(String(row[c]))}`).join(', ')})</span> : null}.
				</p>
			) : (
				<>
					<p>{subject}:</p>
					<ul>
						{cols.map((c) => (
							<li key={c}>
								<span>{human(c)}</span>
								{nums.includes(c) ? <Figure col={c} value={row[c]} /> : <b>{readableDates(String(row[c] ?? '—'))}</b>}
							</li>
						))}
					</ul>
				</>
			)}
		</div>
	);
}

/**
 * The answer as an OpenUI page. A stored page is shown at once; otherwise the agent composes it
 * live (the page builds while it writes), the API checks it and stores it per message. The page
 * reads the answer's rows through Query("answer"); a click on a chart item asks a follow-up.
 */
export const OpenUIAnswer = ({
	messageId,
	question,
	rows,
	fallback,
	onAsk,
	title,
}: {
	messageId: string;
	question: string;
	rows: Record<string, unknown>[];
	fallback: ReactNode;
	onAsk?: (q: string) => void;
	title?: string;
}) => {
	if (rows.length === 1) return <AnswerSentence row={rows[0]} title={title ?? ''} />;
	return <AnswerPage messageId={messageId} question={question} rows={rows} fallback={fallback} onAsk={onAsk} title={title} />;
};

/** The reader picks how the chat draws an answer (Personalization): OpenUI or Open Intelligent UI. */
/** Which visuals an answer was made with: the choice in the Visuals picker applies to answers that arrive after it,
 *  never to existing ones. Remembered per answer in this browser (the last 500). */
const RENDERER_KEY = 'ff_renderer_by_answer';
function rendererFor(messageId: string, current: 'openui' | 'oiu'): 'openui' | 'oiu' {
	try {
		const map = JSON.parse(localStorage.getItem(RENDERER_KEY) ?? '{}') as Record<string, 'openui' | 'oiu'>;
		if (map[messageId]) return map[messageId];
		map[messageId] = current;
		const keys = Object.keys(map);
		for (const k of keys.slice(0, Math.max(0, keys.length - 500))) delete map[k];
		localStorage.setItem(RENDERER_KEY, JSON.stringify(map));
	} catch {
		/* storage unavailable: the current choice */
	}
	return current;
}

const AnswerPage = (props: { messageId: string; question: string; rows: Record<string, unknown>[]; fallback: ReactNode; onAsk?: (q: string) => void; title?: string }) => {
	const personalNow = usePersonal();
	// fixed the first time this answer is drawn: a later switch of Visuals does not redraw it
	// (rendererFor returns the stored choice once an answer has one, so a later switch does not change it)
	const renderer = useMemo(
		() => (personalNow ? rendererFor(props.messageId, personalNow.renderer) : null),
		[personalNow, props.messageId],
	);
	const personal = personalNow && renderer ? { ...personalNow, renderer } : null;
	const [view, setView] = useState<View>('ai');
	const shaped = useMemo(() => longForm(props.rows), [props.rows]);
	const views = useMemo(() => viewOptions(shaped), [shaped]);
	if (!personal) return <div className="ff-openui-fallback" data-no-translate>{props.fallback}</div>;
	const picked = views.find((v) => v.key === view && v.ok && v.widget)?.widget;
	return (
		<div>
			{/* the reader switches the chart type; a view that does not suit the rows is disabled and says why */}
			<div className={oiuStyles.views} role="radiogroup" aria-label="Chart type" style={{ marginBottom: 8 }}>
				{views.map((v) => (
					<button
						key={v.key}
						type="button"
						role="radio"
						aria-checked={view === v.key}
						className={view === v.key ? oiuStyles.viewOn : oiuStyles.view}
						disabled={!v.ok}
						aria-label={v.ok ? v.label : `${v.label}: ${v.why}`}
						title={v.ok ? undefined : v.why}
						onClick={() => setView(v.key)}
					>
						{v.key === 'ai' ? (personal.renderer === 'oiu' ? 'Interactive' : 'Standard') : v.label}
					</button>
				))}
			</div>
			<div data-no-translate>
				{picked ? (
					<ChartView widget={picked} rows={shaped} question={props.question} />
				) : personal.renderer === 'oiu' ? (
					<OIUAnswer {...props} />
				) : (
					<OpenUIAnswerPage {...props} />
				)}
			</div>
		</div>
	);
};

const OpenUIAnswerPage = ({
	messageId,
	question,
	rows,
	fallback,
	onAsk,
}: {
	messageId: string;
	question: string;
	rows: Record<string, unknown>[];
	fallback: ReactNode;
	onAsk?: (q: string) => void;
}) => {
	const [source, setSource] = useState('');
	const [state, setState] = useState<'checking' | 'streaming' | 'ok' | 'failed'>('checking');
	const [note, setNote] = useState<string | null>(null);
	const [applied, setApplied] = useState<AppliedMemory[]>([]);
	const tools = useMemo<ToolMap>(() => ({ answer: async () => ({ rows }) }), [rows]);
	const started = useRef(false);

	useEffect(() => {
		if (started.current) return;
		started.current = true;
		const ctrl = new AbortController();
		(async () => {
			const stored = await answerUiBrowserService.getOpenUiAnswer(messageId).catch(() => null);
			if (stored?.ok) {
				const d = (await stored.json()) as { source: string | null; applied?: AppliedMemory[] };
				// pages from before live queries are composed again
				if (d.source?.includes('Query(')) {
					setSource(d.source);
					setApplied(d.applied ?? []);
					setState('ok');
					return;
				}
			}
			setState('streaming');
			let text = '';
			await streamOpenUI(
				{ kind: 'answer', request: question || 'Show the answer', message_id: messageId, rows },
				(e) => {
					if (e.t === 'chunk') {
						text += e.d;
						setSource(text);
					} else if (e.t === 'retry') {
						text = '';
						setNote('Refining the page…');
					} else if (e.t === 'done') {
						setSource(e.source);
						setApplied(e.applied ?? []);
						setNote(null);
						setState('ok');
					} else if (e.t === 'error') {
						setState('failed');
					}
				},
				ctrl.signal,
			).catch(() => setState('failed'));
		})();
		return () => ctrl.abort();
	}, [messageId, question, rows]);

	if (state === 'failed') return <>{fallback}</>;
	if (state === 'checking' || (state === 'streaming' && !source.includes('Page('))) {
		return (
			<div className="ff-openui-loading">
				<span>
					<span className="ff-openui-dot" /> Composing the answer page…
				</span>
				<div className="ff-openui-fallback">{fallback}</div>
			</div>
		);
	}
	return (
		<>
			{note && <p className="ff-openui-note">{note}</p>}
			<OpenUIPage source={source} tools={tools} streaming={state === 'streaming'} onAsk={onAsk} compact />
			{applied.map((a) => (
				<p key={`${a.scope}${a.id}`} className="ff-applied">
					<span aria-hidden>✓</span> {a.note}{' '}
					<a href="/personalize#memory">Manage</a>
				</p>
			))}
		</>
	);
};

export { chartTitle };
