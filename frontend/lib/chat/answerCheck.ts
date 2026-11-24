/* The label block a chat answer carries (spec 1.3): ```answer-check {json} ```, written by the server
   (auto_ontology/server/chat/answer_check.py). The answer is shown, read aloud and copied without it. */
import type { AnswerCheck } from '@/types/chat';

const BLOCK = /\n*```answer-check\n([\s\S]*?)\n```\s*/;

export function splitCheck(content: string): { text: string; check: AnswerCheck | null } {
	const m = BLOCK.exec(content ?? '');
	if (!m) return { text: content, check: null };
	const text = (content.slice(0, m.index) + content.slice(m.index + m[0].length)).trimEnd();
	try {
		const check = JSON.parse(m[1]) as AnswerCheck;
		return {
			text,
			check: check && Array.isArray(check.figures) && check.figures.length ? check : null,
		};
	} catch {
		return { text, check: null };
	}
}

/** What a hover on a checked figure says: metric, version, source table and period. */
export const figureTitle = (f: AnswerCheck['figures'][number]) =>
	`${f.metric_name ?? f.metric}${f.version ? `, version ${f.version}` : ''} · ${f.source_table} · ${f.period}`;
