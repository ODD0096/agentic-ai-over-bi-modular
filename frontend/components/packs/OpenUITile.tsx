'use client';

/* A tile that is a page written in OpenUI Lang (the bank's earlier custom dashboards, restored). The browser runs the
   program; its charts read the live data through the ECL dataset tool, under this dashboard's filters and period. */

import { useMemo } from 'react';
import { useSearchParams } from 'next/navigation';
import { OpenUIPage } from '@/components/openui/OpenUIPage';
import { useEclTools } from '@/components/eclRiskPage/CustomDashboards';

export function OpenUITile({ program }: { program: string }) {
	const params = useSearchParams();
	const tools = useEclTools();
	const state = useMemo(
		() => ({
			$region: params.get('region') ?? 'all',
			$product: params.get('product') ?? 'all',
			$period: params.get('period') ?? 'qtd',
		}),
		[params],
	);
	if (!program.includes('Page(')) return <p>This page has no program.</p>;
	return <OpenUIPage source={program} tools={tools} state={state} variant="dashboard" />;
}
