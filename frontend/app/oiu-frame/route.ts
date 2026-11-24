// The page an answer widget's sandboxed frame loads (components/chatPage/oiu/SandboxFrame.tsx).
//
// The widget used to run in a srcdoc frame, which inherits the app's content security policy: a nonce-only
// script policy (roadmap spec 0.2) would block the widget's inline scripts and its pinned chart libraries. This
// page is a real URL with the widget's own policy (FRAME_POLICY), so the frame keeps exactly the limits it was
// written for and the app keeps its strict one. It holds no data: the parent posts the widget's document, which
// replaces this one (document.open keeps the policy), and only the parent window is listened to.
import { withPublic } from '@/auth/with-auth';
import { FRAME_POLICY, MSG } from '@/components/chatPage/oiu/frame';

export const dynamic = 'force-static';

const PAGE = `<!doctype html><html><head><meta charset="utf-8"></head><body><script>
(function () {
	addEventListener('message', function (e) {
		var m = e.data;
		if (e.source !== parent || !m || m.type !== '${MSG.doc}' || typeof m.doc !== 'string') return;
		document.open();
		document.write(m.doc);
		document.close();
	});
	parent.postMessage({ type: '${MSG.host}' }, '*');
})();
</script></body></html>`;

export const GET = withPublic(
	() =>
		new Response(PAGE, {
			headers: {
				'Content-Type': 'text/html; charset=utf-8',
				'Content-Security-Policy': `${FRAME_POLICY} frame-ancestors 'self'`,
				'Cache-Control': 'public, max-age=300',
			},
		}),
);
