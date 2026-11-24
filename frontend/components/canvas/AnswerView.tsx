'use client';

/* A chat answer saved to a page: the question, the agent's explanation, and the answer's own rows —
   as bars when it is one measure per category, else as a compact table. Every figure is read from the
   saved rows. */

import { useMemo, useState } from 'react';
import { NodeViewWrapper, type ReactNodeViewProps } from '@tiptap/react';
import { decodeAnswer } from '@/lib/canvas/answer';
import { fmtCell, human, toNumber } from '@/lib/canvas/format';
import { deltaColor, isChange } from '@/lib/deltaTone';
import styles from './canvas.module.css';

const MAX_BARS = 12;

export function AnswerView({ node, selected, deleteNode, editor }: ReactNodeViewProps) {
	const a = useMemo(() => decodeAnswer(node.attrs.data), [node.attrs.data]);
	const [allRows, setAllRows] = useState(false);
	const [full, setFull] = useState(false);
	if (!a) {
		return (
			<NodeViewWrapper className={styles.answer} data-drag-handle>
				<p className={styles.muted}>This saved answer could not be read.</p>
			</NodeViewWrapper>
		);
	}
	const cols = a.columns?.length ? a.columns : Object.keys(a.rows[0] ?? {});
	const nums = cols.filter((c) => a.rows.some((r) => toNumber(r[c]) != null) && a.rows.every((r) => r[c] == null || toNumber(r[c]) != null));
	const labels = cols.filter((c) => !nums.includes(c));
	const asBars = a.rows.length > 1 && a.rows.length <= MAX_BARS && labels.length >= 1 && nums.length >= 1 && nums.length <= 2;
	const time = new Date(a.saved_at);
	const when = Number.isNaN(time.getTime()) ? '' : time.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
	const text = a.text?.trim() ?? '';

	return (
		<NodeViewWrapper className={`${styles.answer} ${selected ? styles.answerOn : ''}`} data-drag-handle>
			<div className={styles.answerHead} contentEditable={false}>
				<span className={styles.answerTag}>From chat{when ? ` · ${when}` : ''}</span>
				<span className={styles.muted}>
					{a.rows.length} {a.rows.length === 1 ? 'row' : 'rows'}
				</span>
				{editor.isEditable && (
					<button type="button" className={styles.iconBtn} onClick={() => deleteNode()} aria-label="Remove this answer from the page">
						×
					</button>
				)}
			</div>
			<div contentEditable={false}>
				<p className={styles.answerQ} data-no-translate>
					{a.question}
				</p>
				{text && (
					<p className={`${styles.answerText} ${full ? '' : styles.clamp}`} data-no-translate>
						{text}
					</p>
				)}
				{text.length > 260 && (
					<button type="button" className={styles.link} onClick={() => setFull((f) => !f)}>
						{full ? 'Show less' : 'Read more'}
					</button>
				)}
				{a.rows.length === 0 ? null : asBars ? (
					<Bars rows={a.rows} label={labels[0]} value={nums[0]} />
				) : (
					<div className={styles.tableWrap}>
						<table className={styles.table}>
							<thead>
								<tr>
									{cols.slice(0, 6).map((c) => (
										<th key={c} className={nums.includes(c) ? styles.num : undefined}>
											{human(c)}
										</th>
									))}
								</tr>
							</thead>
							<tbody>
								{(allRows ? a.rows : a.rows.slice(0, 8)).map((r, i) => (
									<tr key={i}>
										{cols.slice(0, 6).map((c) => {
											const n = toNumber(r[c]);
											const change = n != null && isChange(c);
											return (
												<td
													key={c}
													className={nums.includes(c) ? styles.num : undefined}
													style={change ? { color: deltaColor(n, c), fontWeight: 600 } : undefined}
													data-no-translate={nums.includes(c) ? undefined : ''}
												>
													{change && n! > 0 ? '+' : ''}
													{fmtCell(c, r[c])}
												</td>
											);
										})}
									</tr>
								))}
							</tbody>
						</table>
						{a.rows.length > 8 && (
							<button type="button" className={styles.link} onClick={() => setAllRows((v) => !v)}>
								{allRows ? 'Show fewer rows' : `Show all ${a.rows.length} rows`}
							</button>
						)}
					</div>
				)}
			</div>
		</NodeViewWrapper>
	);
}

function Bars({ rows, label, value }: { rows: Record<string, unknown>[]; label: string; value: string }) {
	const vals = rows.map((r) => toNumber(r[value]) ?? 0);
	const max = Math.max(...vals.map(Math.abs), 1);
	const diverging = vals.some((v) => v < 0);
	const change = isChange(value);
	return (
		<figure className={styles.bars} aria-label={`${human(value)} by ${human(label)}`}>
			<figcaption className={styles.muted}>
				{human(value)} by {human(label)}
			</figcaption>
			{rows.map((r, i) => {
				const v = vals[i];
				const w = (Math.abs(v) / max) * (diverging ? 50 : 100);
				const colour = change || diverging ? deltaColor(v, value) : '#7a3de3';
				return (
					<div key={i} className={styles.barRow}>
						<span className={styles.barLabel} data-no-translate>
							{fmtCell(label, r[label])}
						</span>
						<span className={styles.barTrack}>
							<span
								className={styles.barFill}
								style={{
									width: `${Math.max(w, v === 0 ? 0 : 1)}%`,
									insetInlineStart: diverging ? (v < 0 ? `${50 - w}%` : '50%') : 0,
									background: colour,
								}}
							/>
							{diverging && <span className={styles.barZero} />}
						</span>
						<span className={styles.barValue} style={change ? { color: colour } : undefined}>
							{change && v > 0 ? '+' : ''}
							{fmtCell(value, r[value])}
						</span>
					</div>
				);
			})}
		</figure>
	);
}
