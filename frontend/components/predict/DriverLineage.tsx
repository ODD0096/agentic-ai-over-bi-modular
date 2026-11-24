'use client';

/* Predictive Admin V3, slice 3: "Where does each input come from?" — the target and every driver of one model version,
   from the connector to the column, resolved against the catalog by the API (predict/lineage.py). A source the catalog
   no longer knows is shown as not found; nothing is filled in here. */

import { useEffect, useState } from 'react';
import { api } from '@/lib/predict/api';
import styles from './lineage.module.css';
import { plainError } from '@/lib/failText';

type Input = {
	role: 'target' | 'driver';
	label: string;
	connector?: { id: string; type: string; catalogued: string | null } | null;
	database?: string;
	schema?: string;
	table?: string;
	column?: string | null;
	date_column?: string | null;
	found?: { database: boolean; table: boolean; column: boolean; date_column: boolean };
	column_type?: string | null;
	column_description?: string | null;
	attribute?: string | null;
	owner_id?: string | null;
	unit?: string | null;
	transformation: string;
	availability?: string;
	share: number | null;
	redacted?: boolean;
};

type Lineage = {
	model: {
		id: number;
		version_label: string;
		engine: string;
		mlflow_run_id: string | null;
		data_version: string | null;
	};
	inputs: Input[];
	redacted: boolean;
	note: string;
};

const Segment = ({ kind, name, ok }: { kind: string; name: string; ok: boolean }) => (
	<span className={ok ? styles.seg : styles.segMissing}>
		<span className={styles.segKind}>{kind}</span>
		<span className={styles.segName}>{name}</span>
		{!ok && <span className={styles.segWarn}>not found in the catalog</span>}
	</span>
);

// the path on one line, for the compact cards: connector › database › schema › table › column
const Crumb = ({ x }: { x: Input }) => {
	const parts: [string, boolean][] = [
		[x.connector?.type ?? 'unknown', !!x.connector],
		[x.database ?? '', !!x.found?.database],
		[x.schema ?? '', !!x.found?.table],
		[x.table ?? '', !!x.found?.table],
		[x.column ?? 'row count', !!x.found?.column],
	];
	return (
		<div
			className={styles.crumb}
			aria-label={`Source of ${x.label}`}
			title={parts.map((p) => p[0]).join(' › ')}
		>
			{parts.map(([name, ok], i) => (
				<span key={i} className={ok ? styles.crumbPart : styles.crumbMissing}>
					{name}
				</span>
			))}
		</div>
	);
};

export function DriverLineage({
	modelId,
	compact = false,
}: {
	modelId: number;
	/** cards two across, the path on one line, availability and status in a footer (the studio's Driver sources tab) */
	compact?: boolean;
}) {
	const [data, setData] = useState<Lineage | null>(null);
	const [err, setErr] = useState<string | null>(null);
	useEffect(() => {
		let live = true;
		api<Lineage>(`/api/predict/models/${modelId}/lineage`)
			.then((d) => live && (setData(d), setErr(null)))
			.catch((e: Error) => live && setErr(plainError(e)));
		return () => {
			live = false;
		};
	}, [modelId]);

	return (
		<section
			className={compact ? styles.panelCompact : styles.panel}
			aria-label="Where does each input come from?"
		>
			<header>
				<p className={styles.eyebrow}>Driver sources</p>
				<h3 className={styles.title}>Where does each input come from?</h3>
				{data && (
					<p className={styles.sub}>
						{data.model.version_label} · data version {data.model.data_version ?? '—'}
						{data.model.mlflow_run_id
							? ` · run ${data.model.mlflow_run_id.slice(0, 8)}`
							: ''}
						. {data.note}
					</p>
				)}
			</header>
			{err && <p className={styles.err}>{err}</p>}
			{data?.redacted && (
				<p className={styles.redacted}>
					Source details are shown to people with a predictions role; ask an administrator
					if you need them.
				</p>
			)}
			{data && (
				<ol className={compact ? styles.grid : styles.list}>
					{data.inputs.map((x) =>
						compact ? (
							<li key={`${x.role}:${x.label}`} className={styles.card}>
								<div className={styles.rowHead}>
									<span
										className={
											x.role === 'target' ? styles.roleTarget : styles.role
										}
									>
										{x.role === 'target' ? 'Target' : 'Driver'}
									</span>
									<strong className={styles.label}>{x.label}</strong>
									{x.share !== null && (
										<span className={styles.share}>
											{(x.share * 100).toFixed(0)}%
										</span>
									)}
								</div>
								{!x.redacted && x.found && <Crumb x={x} />}
								<p className={styles.desc}>{x.transformation}</p>
								<footer className={styles.cardFoot}>
									<span>
										{x.redacted
											? 'Source details hidden'
											: `Known ${x.availability ?? '—'}`}
									</span>
									{!x.redacted && x.found && (
										<span
											className={
												x.found.table && x.found.column
													? styles.okChip
													: styles.badChip
											}
										>
											{x.found.table && x.found.column
												? 'In the catalog'
												: 'Not found in the catalog'}
										</span>
									)}
								</footer>
							</li>
						) : (
							<li key={`${x.role}:${x.label}`} className={styles.row}>
								<div className={styles.rowHead}>
									<span
										className={
											x.role === 'target' ? styles.roleTarget : styles.role
										}
									>
										{x.role === 'target' ? 'Target' : 'Driver'}
									</span>
									<strong className={styles.label}>{x.label}</strong>
									{x.share !== null && (
										<span className={styles.share}>
											{(x.share * 100).toFixed(0)}% of the attribution
										</span>
									)}
								</div>
								{!x.redacted && x.found && (
									<div
										className={styles.path}
										aria-label={`Source of ${x.label}`}
									>
										<Segment
											kind="Connector"
											name={x.connector?.type ?? 'unknown'}
											ok={!!x.connector}
										/>
										<Segment
											kind="Database"
											name={x.database ?? ''}
											ok={x.found.database}
										/>
										<Segment
											kind="Schema"
											name={x.schema ?? ''}
											ok={x.found.table}
										/>
										<Segment
											kind="Table"
											name={x.table ?? ''}
											ok={x.found.table}
										/>
										<Segment
											kind="Column"
											name={x.column ?? 'row count'}
											ok={x.found.column}
										/>
									</div>
								)}
								{!x.redacted && x.column_description && (
									<p className={styles.desc}>{x.column_description}</p>
								)}
								<dl className={styles.facts}>
									<div>
										<dt>How it is used</dt>
										<dd>{x.transformation}</dd>
									</div>
									{!x.redacted && (
										<>
											<div>
												<dt>Counts as known</dt>
												<dd>{x.availability}</dd>
											</div>
											<div>
												<dt>By date</dt>
												<dd>{x.date_column ?? '—'}</dd>
											</div>
											<div>
												<dt>Unit</dt>
												<dd>{x.unit ?? 'not recorded'}</dd>
											</div>
											<div>
												<dt>Data owner</dt>
												<dd>
													{x.owner_id
														? x.owner_id
														: 'not recorded in the catalog'}
												</dd>
											</div>
										</>
									)}
								</dl>
							</li>
						),
					)}
				</ol>
			)}
		</section>
	);
}
