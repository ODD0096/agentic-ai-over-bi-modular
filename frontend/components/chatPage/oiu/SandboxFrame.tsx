'use client';

/* An answer widget's sandboxed frame. It loads the host page /oiu-frame (which carries the widget's own content
   security policy) once and hands it each document by message. A new document is written into the same frame, never
   by loading the page again: a second load of the frame was blocked in some browsers (net::ERR_BLOCKED_BY_CLIENT) and
   left the chart empty (owner, 20 Nov 2026). Every document carries a small listener so it can be replaced in turn.
   The frame stays sandbox="allow-scripts" only (an opaque origin). */

import { forwardRef, useEffect, useImperativeHandle, useRef, type CSSProperties } from 'react';
import { MSG } from './frame';

type Props = {
	doc: string;
	title: string;
	className?: string;
	style?: CSSProperties;
	/** the document has been handed over; messages posted from now on reach its scripts */
	onWritten?: () => void;
};

// written at the start of every document: it takes the next document from the parent window, as the host page does
const RELAY = `<script>addEventListener('message',function(e){var m=e.data;if(e.source!==parent||!m||m.type!=='${MSG.doc}'||typeof m.doc!=='string')return;document.open();document.write(m.doc);document.close();});</script>`;
const withRelay = (doc: string) => (/<head[^>]*>/i.test(doc) ? doc.replace(/<head[^>]*>/i, (h) => h + RELAY) : RELAY + doc);

export const SandboxFrame = forwardRef<HTMLIFrameElement, Props>(function SandboxFrame(
	{ doc, title, className, style, onWritten },
	ref,
) {
	const inner = useRef<HTMLIFrameElement>(null);
	useImperativeHandle(ref, () => inner.current as HTMLIFrameElement, []);
	const docRef = useRef(doc);
	const writtenRef = useRef(onWritten);
	const ready = useRef(false); // the host page has asked for its document
	const sent = useRef<string | null>(null);

	const send = () => {
		const win = inner.current?.contentWindow;
		if (!win || !ready.current || sent.current === docRef.current) return;
		sent.current = docRef.current;
		win.postMessage({ type: MSG.doc, doc: withRelay(docRef.current) }, '*');
		writtenRef.current?.();
	};

	useEffect(() => {
		writtenRef.current = onWritten;
		docRef.current = doc;
		send();
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [onWritten, doc]);

	useEffect(() => {
		const onMessage = (e: MessageEvent) => {
			const win = inner.current?.contentWindow;
			if (!win || e.source !== win) return;
			const m = e.data as { type?: unknown } | null;
			if (!m || m.type !== MSG.host) return;
			ready.current = true;
			sent.current = null;
			send();
		};
		window.addEventListener('message', onMessage);
		return () => window.removeEventListener('message', onMessage);
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, []);

	return (
		<iframe
			ref={inner}
			title={title}
			className={className}
			sandbox="allow-scripts"
			referrerPolicy="no-referrer"
			src="/oiu-frame"
			style={style}
		/>
	);
});
