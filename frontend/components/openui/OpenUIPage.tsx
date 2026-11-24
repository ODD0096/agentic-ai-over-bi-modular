'use client';

/* An OpenUI page in ECL Narrator. The program comes from the agent (streamed while it writes),
   the data from Query() calls answered by the host's tools, filters live in $variables, and a
   click on a chart item fires the OpenUI action continue_conversation. No Mutation and no
   model-written Action are allowed (the server refuses them). */

import { useMemo, useState } from 'react';
import { Renderer, createLibrary, defineComponent, reactive, type ActionEvent, type Library } from '@openuidev/react-lang';
import { buildLibrary } from '@/lib/openui/library';
import { renderers } from './renderers';
import styles from './openui.module.css';

export const library: Library = buildLibrary(renderers, {
	defineComponent,
	createLibrary,
	reactive: reactive as unknown as <T>(s: T) => T,
});

export type ToolMap = Record<string, (args: Record<string, unknown>) => Promise<unknown>>;

export function OpenUIPage({
	source,
	tools,
	streaming = false,
	state,
	onAsk,
	label = 'Live data',
	compact = false,
	variant,
}: {
	source: string;
	tools: ToolMap;
	streaming?: boolean;
	/** Values for $variables, e.g. the host's filters ({ $region: 'GCC' }). */
	state?: Record<string, unknown>;
	/** A follow-up question from a click on a chart item. */
	onAsk?: (question: string) => void;
	label?: string;
	/** A chat answer card: tighter and narrower than a dashboard page. */
	compact?: boolean;
	/** A custom dashboard tab: drawn exactly like the ECL overview (its cards, bars and tabs), without its own
	    title, marker or filter bar, which the dashboard page already shows. */
	variant?: 'dashboard';
}) {
	const [errors, setErrors] = useState(0);
	const initialState = useMemo(() => state, [state]);
	const onAction = (e: ActionEvent) => {
		if (e.type === 'continue_conversation') {
			const msg = String((e.params as { message?: string })?.message ?? e.humanFriendlyMessage ?? '');
			if (msg) onAsk?.(msg);
		}
	};
	return (
		<figure
			className={`${styles.frame} ${streaming ? styles.streaming : ''} ${compact ? styles.compact : ''} ${variant === 'dashboard' ? styles.dash : ''}`}
			data-view="openui"
		>
			<span className={styles.marker} title="Built by the agent; every value is read live from the data">
				{streaming ? <span className={styles.liveDot} /> : '✦'} {streaming ? 'Composing live…' : label}
			</span>
			<Renderer
				response={source}
				library={library}
				isStreaming={streaming}
				toolProvider={tools}
				initialState={initialState}
				onAction={onAction}
				onParseResult={(r) => setErrors(r?.meta.errors.length ?? 0)}
				queryLoader={<span className={styles.queryLoader}>Loading data…</span>}
				publishObservability={false}
			/>
			{!streaming && errors > 0 && <p className={styles.missing}>Part of this page could not be drawn.</p>}
		</figure>
	);
}
