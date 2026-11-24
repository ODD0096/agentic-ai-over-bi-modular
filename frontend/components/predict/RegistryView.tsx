'use client';

/* The model registry and run tracking, kept in MLflow and shown in Frontier Finance's own screens (Governance &
   Monitoring → Runs & registry): the organisation's MLflow workspace in figures and one card per registered model
   (which version carries the alias "production", who authorised it and when). MLflow records and compares; approving,
   deploying and rolling back happen in the approval center, with a named person and a reason. */

import { useCallback, useEffect, useState } from 'react';
import shared from '@/components/packs/packs.module.css';
import { api } from '@/lib/predict/api';
import base from './predict.module.css';
import cand from './candidates.module.css';

export type MlflowStatus = {
	available: boolean;
	note?: string;
	workspace?: string;
	ui?: string;
	runs?: number;
	last_sync?: number | null;
	experiments?: { id: string; name: string; spec_id: number | null; live: boolean; url: string }[];
	runs_by_model_version?: Record<string, { run_id: string; experiment_id: string; url: string }>;
	registered_models?: {
		name: string;
		url: string;
		spec_id: number | null;
		production_version: string | null;
		versions: {
			version: string;
			run_id: string;
			alias: string | null;
			model_version_id: string | null;
			label: string | null;
			deployment: string | null;
			authorised_by: string | null;
			authorised_at: string | null;
			url: string;
		}[];
	}[];
};

/** The workspace's state, loaded once the governance area is open. */
export function useMlflow(enabled: boolean): [MlflowStatus | null, () => void] {
	const [s, setS] = useState<MlflowStatus | null>(null);
	const load = useCallback(() => {
		api<MlflowStatus>('/api/predict/mlflow')
			.then(setS)
			.catch((e: Error) => setS({ available: false, note: e.message }));
	}, []);
	useEffect(() => {
		if (enabled) load();
	}, [enabled, load]);
	return [s, load];
}

const when = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '—');

export function RegistryView({
	status,
	reload,
	canSync,
	who,
}: {
	status: MlflowStatus | null;
	reload: () => void;
	canSync: boolean;
	who: (id?: string) => string;
}) {
	const [busy, setBusy] = useState(false);
	const [msg, setMsg] = useState<string | null>(null);
	const sync = async () => {
		setBusy(true);
		setMsg(null);
		try {
			const r = await api<{ runs_logged: number; predictions_registered: number }>('/api/predict/mlflow/sync', { method: 'POST' });
			setMsg(`Up to date: ${r.runs_logged} run(s) logged, ${r.predictions_registered} prediction(s) in the registry.`);
			reload();
		} catch (e) {
			setMsg((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	if (!status) return <div className={shared.card} aria-busy="true" style={{ minHeight: 120 }} />;
	// without a tracking server, runs are still listed below from the local store
	if (!status.available)
		return (
			<section className={shared.card} aria-label="MLflow">
				<h2 className={shared.cardTitle}>MLflow</h2>
				<p className={shared.empty}>{status.note ?? 'MLflow is not available.'}</p>
			</section>
		);
	const models = status.registered_models ?? [];
	const exps = (status.experiments ?? []).filter((e) => e.live);
	return (
		<>
			<section className={shared.kpis} aria-label="Tracking">
				{(
					[
						['MLflow workspace', status.workspace],
						['Experiments', exps.length],
						['Runs', status.runs ?? 0],
						['Registered models', models.length],
						['In production', models.filter((m) => m.production_version).length],
					] as const
				).map(([l, v]) => (
					<div key={l} className={shared.kpi}>
						<span className={shared.kpiLabel}>{l}</span>
						<span className={shared.kpiVal} style={l === 'MLflow workspace' ? { fontSize: '1rem' } : undefined}>
							{v}
						</span>
					</div>
				))}
			</section>
			<div className={base.actions}>
				{canSync && (
					<button type="button" className={base.btn} disabled={busy} onClick={() => void sync()}>
						{busy ? 'Bringing MLflow up to date…' : 'Bring MLflow up to date'}
					</button>
				)}
				{msg && <span className={base.small}>{msg}</span>}
			</div>

			<section aria-label="Model registry">
				<h2 className={shared.cardTitle} style={{ margin: '6px 0 10px' }}>
					Model registry
				</h2>
				<ul className={cand.grid}>
					{models.map((m) => {
						const prod = m.versions.find((v) => v.alias === 'production');
						return (
							<li key={m.name} className={cand.card} aria-label={m.name}>
								<div className={cand.head}>
									<span className={cand.kind}>Registered model</span>
									<span className={`${cand.pill} ${cand[prod ? 'pill_ok' : 'pill_warn']}`}>
										{prod ? `production: v${prod.version}` : 'not in production'}
									</span>
								</div>
								<h3 className={cand.title}>{m.name}</h3>
								<p className={cand.summary}>
									{prod
										? `${prod.label ?? `v${prod.version}`} authorised by ${prod.authorised_by ? who(prod.authorised_by) : '—'} on ${when(prod.authorised_at)}.`
										: 'No version is in production.'}
								</p>
								<div className={cand.facts}>
									<span>
										<small>Versions</small>
										{m.versions.length}
									</span>
									<span>
										<small>Earlier</small>
										{m.versions.filter((v) => v.deployment && v.deployment !== 'active').length}
									</span>
									<span>
										<small>Alias</small>
										{prod ? 'production' : '—'}
									</span>
								</div>
								{prod?.run_id && (
									<div className={cand.actions}>
										<a className={cand.ghost} href={`?tab=runs&run=${prod.run_id}`}>
											Training run
										</a>
									</div>
								)}
							</li>
						);
					})}
				</ul>
				{!models.length && <p className={shared.empty}>No model has been authorised for production yet.</p>}
			</section>

		</>
	);
}
