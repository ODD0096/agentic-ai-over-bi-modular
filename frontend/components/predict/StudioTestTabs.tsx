'use client';

/* 03 Test & drivers in the studio, as in the reference: under the model summary and the risk check, one row of
   sub-tabs instead of one long page — Impact waterfall · Driver timeline · Relationships · Driver sources · Training data
   · 04 External datasets · Compare models. The driver views follow one model picker. Each tab is an existing view. */

import { useState, type ReactNode } from 'react';
import { DriverImpact } from './DriverImpact';
import { DriverLineage } from './DriverLineage';
import { DriverTimeline } from './DriverTimeline';
import { DriverXY } from './DriverXY';
import { TrainingData } from './TrainingData';
import styles from './studio.module.css';

const TABS = [
	['waterfall', 'Impact waterfall'],
	['timeline', 'Driver timeline'],
	['relationships', 'Relationships'],
	['sources', 'Driver sources'],
	['training', 'Training data'],
	['external', '04 External datasets'],
	['compare', 'Compare models'],
] as const;
type Tab = (typeof TABS)[number][0];
const DRIVER_TABS: Tab[] = ['waterfall', 'timeline', 'relationships', 'sources'];

export function StudioTestTabs({
	model,
	picker,
	versions,
	datasetId,
	external,
	onSwitch,
}: {
	/** the model version the driver views explain */
	model: number;
	/** the model picker, shared by the driver views */
	picker: ReactNode;
	/** the version table */
	versions: ReactNode;
	datasetId: number | null;
	external: ReactNode;
	onSwitch: (id: number) => void;
}) {
	const [tab, setTab] = useState<Tab>('waterfall');
	return (
		<section className={styles.subtabs} aria-label="Driver analysis">
			<header className={styles.subHead}>
				<div>
					<p className={styles.pageEyebrow}>Step 03 / Explainability</p>
					<h3 className={styles.sectionTitle}>Driver analysis</h3>
				</div>
				<div className={styles.subBar} role="tablist" aria-label="Driver analysis views">
					{TABS.map(([k, label]) => (
						<button
							key={k}
							type="button"
							role="tab"
							aria-selected={tab === k}
							className={tab === k ? styles.subOn : styles.subItem}
							onClick={() => setTab(k)}
						>
							{label}
						</button>
					))}
				</div>
			</header>
			{DRIVER_TABS.includes(tab) && <div className={styles.subPicker}>{picker}</div>}
			<div role="tabpanel" aria-label={TABS.find((t) => t[0] === tab)?.[1]}>
				{tab === 'waterfall' && (
					<DriverImpact
						key={model}
						modelVersionId={model}
						onSwitch={onSwitch}
						only="waterfall"
					/>
				)}
				{tab === 'timeline' && <DriverTimeline key={model} modelVersionId={model} />}
				{tab === 'relationships' && <DriverXY key={model} modelVersionId={model} />}
				{tab === 'sources' && <DriverLineage key={model} modelId={model} compact />}
				{tab === 'training' &&
					(datasetId ? (
						<TrainingData datasetId={datasetId} />
					) : (
						<p className={styles.subNote}>
							No training data is recorded for this experiment yet.
						</p>
					))}
				{tab === 'external' && external}
				{tab === 'compare' && versions}
			</div>
		</section>
	);
}
