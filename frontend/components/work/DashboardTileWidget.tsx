'use client';

/* A dashboard's tile as a Home widget (owner, 19 Nov 2026: "more widgets here, the widget types of the dashboards we
   are updating"): `tile:<dashboard>:<tile>` draws that tile from the dashboard's own figures (the same API and the same
   chart), in the cockpit's glass card, with ↗ to the dashboard. A dashboard is read once however many of its tiles are
   in the column. */

import Link from 'next/link';
import { useEffect, useState } from 'react';
import h$ from '@/components/home/home.module.css';
import { TileBody, getJson, type Glossary, type Target, type Tile } from '@/components/packs/tiles';
import w from './work.module.css';
import { plainError } from '@/lib/failText';

type Dash = { title: string; tiles: Tile[]; glossary: Glossary[]; targets: Target[] };

const cache = new Map<string, Promise<Dash>>();
const read = (id: string) => {
	if (!cache.has(id)) {
		const p = getJson<Dash>(`/api/packs/dashboards/${encodeURIComponent(id)}`);
		// a failed read is not kept, so the next render asks again
		p.catch(() => cache.delete(id));
		cache.set(id, p);
	}
	return cache.get(id)!;
};

export function DashboardTileWidget({ id }: { id: string }) {
	const [, dashId = '', tileId = ''] = id.split(':');
	const [got, setGot] = useState<{ dash: Dash; tile: Tile | null } | null>(null);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => {
		let live = true;
		read(dashId)
			.then(
				(d) =>
					live && setGot({ dash: d, tile: d.tiles.find((t) => t.id === tileId) ?? null }),
			)
			.catch((e: Error) => live && setError(plainError(e)));
		return () => {
			live = false;
		};
	}, [dashId, tileId]);
	const tile = got?.tile;
	return (
		<div className={`${h$.card} ${w.tileWidget}`}>
			<div className={h$.cardHead}>
				<span className={h$.cardTitle}>
					{tile?.title ?? '…'}
					{got ? <small className={w.tileWidgetFrom}>{got.dash.title}</small> : null}
				</span>
				<Link
					href={`/dashboards/${dashId}`}
					className={h$.roundBtn}
					aria-label={`Open ${got?.dash.title ?? 'the dashboard'}`}
				>
					↗
				</Link>
			</div>
			{error ? <p className={h$.muted}>Could not be read just now.</p> : null}
			{got && !tile ? (
				<p className={h$.muted}>This tile is no longer on its dashboard.</p>
			) : null}
			{tile ? (
				<div className={w.tileWidgetBody} data-no-translate>
					{tile.error ? (
						<p className={h$.muted}>{tile.error}</p>
					) : (
						<TileBody
							tile={tile}
							targets={got!.dash.targets}
							glossary={got!.dash.glossary}
						/>
					)}
				</div>
			) : null}
		</div>
	);
}
