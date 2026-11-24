/* The contract for a chat answer saved to a canvas page (shared by the editor, the chat's
   "Save to canvas", the agent and the Word / PowerPoint / Excel synthesis).

   In the page (TipTap JSON / Yjs) a saved answer is one atom block node:
     { type: 'eclAnswer', attrs: { data: '<JSON string of SavedAnswer>' } }
   The attribute is a JSON *string* so it survives Yjs / y-prosemirror unchanged. */

export type SavedAnswer = {
	message_id: string;
	question: string;
	/** the agent's explanation text */
	text: string;
	/** the answer's rows as the data returned them (at most 200), and their column names in order */
	rows: Record<string, unknown>[];
	columns: string[];
	sql?: string | null;
	/** the OpenUI program of the answer's visual, when it had one */
	source?: string | null;
	renderer: 'openui' | 'oiu' | 'sentence' | 'table';
	saved_at: string;
	saved_by: string;
};

export const ANSWER_NODE = 'eclAnswer';
export const MAX_SAVED_ROWS = 200;

export const encodeAnswer = (a: SavedAnswer) => JSON.stringify({ ...a, rows: a.rows.slice(0, MAX_SAVED_ROWS) });
export function decodeAnswer(data: unknown): SavedAnswer | null {
	try {
		const a = typeof data === 'string' ? JSON.parse(data) : data;
		return a && typeof a === 'object' && Array.isArray((a as SavedAnswer).rows) ? (a as SavedAnswer) : null;
	} catch {
		return null;
	}
}
