'use client';

/* A widget tile on a dashboard, opened large: the same centered glass inspector as in the Widget Library, with the
   instance's own result (read again in the reader's scope) and its definition. Read-only: changing its filters
   happens in the Widget Library. */

import { useEffect, useState } from 'react';
import { getJson, type Tile } from '@/components/packs/tiles';
import type { WidgetResult, WidgetSummary } from '@/types/widgets';
import { WidgetInspector } from './WidgetInspector';
import { InspectorExtra, hasInspectorExtra } from '@/components/optimization/InspectorExtra';
import { plainError } from '@/lib/failText';

export function WidgetTileInspector({ tile, onClose }: { tile: Tile; onClose: () => void }) {
	const [def, setDef] = useState<WidgetSummary | null>(null);
	const [result, setResult] = useState<WidgetResult | null>(null);
	const [note, setNote] = useState<string | null>(null);
	useEffect(() => {
		if (!tile.logical_id || !tile.instance_id) return;
		getJson<WidgetSummary>(`/api/widgets/definitions/${encodeURIComponent(tile.logical_id)}`)
			.then(setDef)
			.catch((e: Error) => setNote(plainError(e)));
		getJson<WidgetResult>(
			`/api/widgets/instances/${encodeURIComponent(tile.instance_id)}/result`,
		)
			.then(setResult)
			.catch((e: Error) => setNote(plainError(e)));
	}, [tile.logical_id, tile.instance_id]);
	const fallback: WidgetSummary = def ?? {
		logical_id: tile.logical_id ?? '',
		revision: tile.widget?.resolved_definition_revision ?? 1,
		content_hash: '',
		lifecycle: tile.widget?.lifecycle ?? '',
		display_name: tile.title ?? '',
		description: '',
		business_question: tile.subtitle ?? '',
		category: '',
		visualization: '',
		provider: { kind: '', ref: '' },
		owner: '',
		value_classes: [],
		filter_schema: {},
		inspector: { id: '', tabs: [] },
		allowed_placements: [],
		ai_label_policy: 'deterministic',
		tags: [],
		origin: '',
		retired: false,
	};
	const sim = def ? hasInspectorExtra(def.inspector.id) : false;
	return (
		<WidgetInspector
			definition={fallback}
			result={result}
			loading={!result}
			note={note}
			onClose={onClose}
			extra={def && sim ? <InspectorExtra inspectorId={def.inspector.id} /> : null}
		/>
	);
}
