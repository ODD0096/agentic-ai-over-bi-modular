'use client';

/* One renderer for every widget (Step 02 §9.1): a canonical result is drawn by the shared dashboard charts
   (packs/tiles.tsx TileBody → packs/charts.tsx) or, for an official forecast, by the existing ForecastWidget. No
   chart runtime of its own and no arithmetic: every figure is a row of the server result. A result without figures
   shows its status and reason instead. Modes change presentation only (compact / expanded / embedded). */

import { ForecastWidget, type Kind, type WidgetData } from '@/components/predict/ForecastWidget';
import { TileBody, type Tile } from '@/components/packs/tiles';
import { setMoneySymbol, type Row } from '@/components/packs/charts';
import { useTenant } from '@/lib/tenant/context';
import type { WidgetResult } from '@/types/widgets';
import { WidgetStatus, hasFigures } from './WidgetStatus';
import styles from './widgets.module.css';

export type Mode = 'compact' | 'expanded' | 'embedded';

/** The result as a pack tile (the renderer contract every dashboard already draws). */
export function asTile(r: WidgetResult): Tile {
	const render = r.render as Record<string, unknown>;
	const type = (render.tile_type as Tile['type']) ?? 'table';
	return {
		id: `${r.logical_id}`,
		type,
		title: r.title,
		subtitle: r.subtitle ?? undefined,
		rows: r.rows as Row[],
		sources: [],
		format: render.format as Tile['format'],
		order: render.order as string[] | undefined,
		dashed: render.dashed as string[] | undefined,
		x_type: render.x_type as Tile['x_type'],
		better: render.better as string | undefined,
		prev_label: render.prev_label as string | undefined,
		center_label: render.center_label as string | undefined,
		caption: render.caption as string | undefined,
		columns: render.columns as Tile['columns'],
		series: render.series as string[] | undefined,
		span: render.span as number | undefined,
	};
}

export function WidgetRenderer({
	result,
	mode = 'expanded',
}: {
	result: WidgetResult;
	mode?: Mode;
}) {
	// money in the result's own currency (the organisation's as a fallback), never the chart default "$"
	const tenant = useTenant();
	const ccy = result.currency || tenant?.reporting_currency || null;
	setMoneySymbol(ccy ? `${ccy} ` : null);
	if (!hasFigures(result)) return <WidgetStatus result={result} expanded={mode === 'expanded'} />;
	const render = result.render as Record<string, unknown>;
	const cls = `${styles.render} ${mode === 'compact' ? styles.renderCompact : ''}`;
	if (render.tile_type === 'forecast' && render.forecast) {
		return (
			<div className={cls}>
				<ForecastWidget
					kind={((render.kind as Kind) ?? 'line') as Kind}
					title={result.title}
					d={render.forecast as WidgetData}
				/>
			</div>
		);
	}
	return (
		<div className={cls} data-no-translate>
			<TileBody tile={asTile(result)} targets={[]} glossary={[]} />
		</div>
	);
}
