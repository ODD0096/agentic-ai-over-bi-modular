/* The agent writes into a page in a small Markdown (## headings, - bullets, 1. steps, **bold**,
   paragraphs). This turns it into TipTap JSON, so nothing the agent writes is ever parsed as HTML. */

type Mark = { type: 'bold' | 'italic' };
type Inline = { type: 'text'; text: string; marks?: Mark[] };
type Block = { type: string; attrs?: Record<string, unknown>; content?: (Block | Inline)[] };

function inline(text: string): Inline[] {
	const out: Inline[] = [];
	const re = /(\*\*([^*]+)\*\*|\*([^*]+)\*)/g;
	let last = 0;
	for (let m = re.exec(text); m; m = re.exec(text)) {
		if (m.index > last) out.push({ type: 'text', text: text.slice(last, m.index) });
		if (m[2]) out.push({ type: 'text', text: m[2], marks: [{ type: 'bold' }] });
		else if (m[3]) out.push({ type: 'text', text: m[3], marks: [{ type: 'italic' }] });
		last = m.index + m[0].length;
	}
	if (last < text.length) out.push({ type: 'text', text: text.slice(last) });
	return out.filter((t) => t.text.length);
}

const para = (text: string): Block => {
	const c = inline(text.trim());
	return c.length ? { type: 'paragraph', content: c } : { type: 'paragraph' };
};

export function markdownToBlocks(md: string): Block[] {
	const blocks: Block[] = [];
	let list: Block | null = null;
	let paraLines: string[] = [];
	const flushPara = () => {
		if (paraLines.length) blocks.push(para(paraLines.join(' ')));
		paraLines = [];
	};
	const flushList = () => {
		if (list) blocks.push(list);
		list = null;
	};
	for (const raw of md.replace(/\r/g, '').split('\n')) {
		const line = raw.trimEnd();
		const h = /^(#{1,3})\s+(.*)$/.exec(line);
		const b = /^\s*[-*•]\s+(.*)$/.exec(line);
		const n = /^\s*\d+[.)]\s+(.*)$/.exec(line);
		if (!line.trim()) {
			flushPara();
			flushList();
		} else if (h) {
			flushPara();
			flushList();
			blocks.push({ type: 'heading', attrs: { level: Math.max(2, Math.min(3, h[1].length)) }, content: inline(h[2]) });
		} else if (b || n) {
			flushPara();
			const type = b ? 'bulletList' : 'orderedList';
			if (!list || list.type !== type) {
				flushList();
				list = { type, content: [] };
			}
			list.content!.push({ type: 'listItem', content: [para((b ?? n)![1])] });
		} else {
			flushList();
			paraLines.push(line.replace(/^>\s?/, ''));
		}
	}
	flushPara();
	flushList();
	return blocks.length ? blocks : [{ type: 'paragraph' }];
}
