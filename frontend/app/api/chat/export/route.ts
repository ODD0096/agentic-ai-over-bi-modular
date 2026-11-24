// Route Handler that proxies GET /api/chat/export to the FastAPI backend: the caller's own conversation as a PDF,
// Word or PowerPoint file. The chat answers "export this as PDF / Word / PowerPoint" with a link to this route.
// The file is relayed as bytes with its name, so the browser downloads it.

import { withPermission } from '@/auth/with-auth';
import { findOwnedConversation } from '@/lib/chatConversations';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';

const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';
const FORMATS = new Set(['pdf', 'docx', 'pptx']);

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

export const GET = withPermission({ conversation: ['read'] })(async (req, { user }) => {
	const params = new URL(req.url).searchParams;
	const conversationId = params.get('conversation_id');
	const format = params.get('format') ?? '';
	const lang = params.get('lang') === 'nl' ? 'nl' : 'en';
	// one question and its answer (the deck a "create a deck on ..." message asked for)
	const turn = /^[1-9]\d{0,4}$/.test(params.get('turn') ?? '') ? `&turn=${params.get('turn')}` : '';
	if (!FORMATS.has(format)) {
		return new Response('format must be pdf, docx or pptx', { status: 422 });
	}
	const conversation = conversationId ? await findOwnedConversation(user, conversationId) : null;
	if (!conversation) {
		return new Response('Conversation not found', { status: 404 });
	}

	const upstream = await fetch(
		`${PYTHON_API_URL}/api/chat/export?conversation_id=${encodeURIComponent(conversation.id)}&format=${format}&lang=${lang}${turn}`,
		{ headers: buildInternalIdentityHeaders(user.id) },
	);
	if (!upstream.ok) {
		return new Response(await upstream.text(), { status: upstream.status || 502 });
	}
	return new Response(await upstream.arrayBuffer(), {
		status: 200,
		headers: {
			'Content-Type': upstream.headers.get('content-type') ?? 'application/octet-stream',
			'Content-Disposition':
				upstream.headers.get('content-disposition') ??
				`attachment; filename="conversation.${format}"`,
			'Cache-Control': 'no-store',
		},
	});
});
