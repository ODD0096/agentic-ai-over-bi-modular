'use client';

/* The package's two simulated walkthroughs (owner, 20 Nov 2026: "both" — next to the real Treasury tutorial). Every
   value comes from the package's demo profile (demo.ts), every action changes this page's state only, and every step
   says so: no endpoint exists, nothing authenticates, runs, checks or publishes. The package's state machine is kept:
   a run comes before the checks, a failed check blocks publishing, publishing needs the reviewer's sign-off, and a
   new run or a failure takes back an earlier sign-off and publication. */

import { useState } from 'react';
import { MARKS } from './catalogue';
import { DEMO } from './demoProfiles';
import { STEPS } from './Studio';
import s from './dataOperations.module.css';

const GUIDE = [
	'The package picks a precise vendor product, not a generic database type.',
	'The form is filled with the package’s example endpoint and secret reference. Validating checks the form here only: no request leaves this page.',
	'Discovered objects and sample rows are the package’s examples, not read from the vendor.',
	'The pipeline graph: source → raw → standardise → curated → quality → publish. A simulated run fills the counts.',
	'Source fields mapped to the business contract; a steward accepts mappings, AI may only suggest them.',
	'Five checks. Turn on a blocking failure to see publishing stop.',
	'Publishing needs every check passed and the reviewer’s sign-off.',
	'The modelled path from the source to the metrics and the screens that use them.',
	'Run history and freshness, as this page recorded them.',
];

export function Demo({ kind, exit }: { kind: 'sap' | 'databricks'; exit: () => void }) {
	const p = DEMO[kind];
	const [step, setStep] = useState(0);
	const [valid, setValid] = useState(false);
	const [ran, setRan] = useState(false);
	const [fail, setFail] = useState(false);
	const [approved, setApproved] = useState(false);
	const [published, setPublished] = useState(false);
	const run = () => {
		setRan(true);
		setApproved(false);
		setPublished(false);
	};
	const fields: [string, string | undefined][] =
		kind === 'sap'
			? [
					['SAP tenant base URL', p.endpoint],
					['SAP client', p.client],
					['Company codes', p.companyCodes],
					['OData service', p.api],
					['Authentication', p.auth],
					['Secret reference (example only)', p.secret],
				]
			: [
					['Workspace URL', p.endpoint],
					['SQL warehouse ID', p.warehouseId],
					['Catalog', p.catalog],
					['Schema', p.schema],
					['Authentication', p.auth],
					['Secret reference (example only)', p.secret],
				];
	const sim = <span className={s.chip}>Simulated</span>;
	// one step's content is shown at a time, picked by its index: never rendered as a list
	/* eslint-disable react/jsx-key */
	const body = [
		<>
			<div className={s.setupHead}>
				<span
					className={s.mark}
					aria-hidden="true"
					style={{ color: kind === 'sap' ? '#0b89d7' : '#ff3621' }}
				>
					<svg viewBox="0 0 24 24" fill="currentColor">
						<path d={MARKS[kind]} />
					</svg>
				</span>
				<div>
					<h3 className={s.cardTitle}>{p.title}</h3>
					<p className={s.cardSub}>
						{p.source} · {p.object} → {p.product}
					</p>
				</div>
			</div>
			<p className={s.p}>{p.productDesc}.</p>
		</>,
		<>
			<div className={s.form}>
				{fields.map(([l, v]) => (
					<label key={l} className={s.field}>
						{l}
						<input value={v ?? ''} readOnly />
					</label>
				))}
			</div>
			<div className={s.actions}>
				<button type="button" className={s.secondary} onClick={() => setValid(true)}>
					Validate the form
				</button>
				{valid ? <span className={s.chip}>Form complete · not connected</span> : sim}
			</div>
		</>,
		<>
			<p className={s.cardSub}>Primary object: {p.object}</p>
			<div className={s.tableWrap}>
				<table className={s.table}>
					<thead>
						<tr>
							{p.cols.map((c) => (
								<th key={c}>{c}</th>
							))}
						</tr>
					</thead>
					<tbody>
						{p.data.map((r, i) => (
							<tr key={i}>
								{r.map((c, j) => (
									<td key={j}>{c}</td>
								))}
							</tr>
						))}
					</tbody>
				</table>
			</div>
		</>,
		<>
			<ol className={s.flow}>
				{['Source', 'Raw', 'Standardise', 'Curated', 'Quality gate', 'Publish'].map(
					(x, i) => (
						<li key={x} className={ran ? s.flowDone : ''}>
							<b>{x}</b>
							<small>
								{
									[
										p.object,
										'append-only batches',
										'typed and mapped',
										p.product,
										'5 checks',
										p.product,
									][i]
								}
							</small>
						</li>
					),
				)}
			</ol>
			<div className={s.actions}>
				<button type="button" className={s.primary} onClick={run}>
					Simulate a run
				</button>
				{ran ? <span className={s.chip}>Simulated run: {p.counts.raw} rows</span> : sim}
			</div>
		</>,
		<div className={s.tableWrap}>
			<table className={s.table}>
				<thead>
					<tr>
						<th>Source field</th>
						<th>Contract field ({p.product})</th>
					</tr>
				</thead>
				<tbody>
					{p.map.map(([a, b]) => (
						<tr key={a}>
							<td>{a}</td>
							<td>{b}</td>
						</tr>
					))}
				</tbody>
			</table>
		</div>,
		<>
			<div className={s.list}>
				{p.checks.map((c, i) => (
					<div key={c} className={s.row}>
						<span className={s.rowMain}>
							<span className={s.rowTitle}>{c}</span>
							<span className={s.rowSub}>
								{i === 0
									? 'blocking check'
									: 'checked against the example contract'}
							</span>
						</span>
						<span className={`${s.chip} ${!ran ? '' : fail && i === 0 ? s.bad : s.ok}`}>
							{!ran ? 'Not run' : fail && i === 0 ? 'Fail' : 'Pass'}
						</span>
					</div>
				))}
			</div>
			<label className={`${s.field} ${s.check}`}>
				<input
					type="checkbox"
					checked={fail}
					onChange={(e) => {
						setFail(e.target.checked);
						setApproved(false);
						setPublished(false);
					}}
				/>
				Inject a blocking failure (simulated)
			</label>
			{!ran && <p className={s.cardSub}>Simulate a run under Pipeline first.</p>}
		</>,
		<>
			<label className={`${s.field} ${s.check}`}>
				<input
					type="checkbox"
					checked={approved}
					disabled={!ran || fail}
					onChange={(e) => setApproved(e.target.checked)}
				/>
				Reviewer sign-off (simulated)
			</label>
			<div className={s.actions}>
				<button
					type="button"
					className={s.primary}
					disabled={!ran || fail || !approved}
					onClick={() => setPublished(true)}
				>
					Publish (simulated)
				</button>
				{published ? <span className={s.chip}>Published on this page only</span> : sim}
			</div>
			{(!ran || fail) && (
				<p className={s.msgBad}>{!ran ? 'No run yet.' : 'Blocked: a check failed.'}</p>
			)}
		</>,
		<ol className={s.flow}>
			{[
				['Source', p.source],
				['Raw', 'source snapshot'],
				['Standardise', 'canonical mapping'],
				['Curated', p.product],
				['Metrics', kind === 'sap' ? 'revenue · EBITDA' : 'refinery throughput'],
				['Used by', 'dashboards · diagnostics · FP&A'],
			].map(([a, b]) => (
				<li key={a}>
					<b>{a}</b>
					<small>{b}</small>
				</li>
			))}
		</ol>,
		<dl className={s.facts}>
			<dt>Latest run</dt>
			<dd>{ran ? 'simulated, succeeded' : 'none'}</dd>
			<dt>Quality</dt>
			<dd>{!ran ? 'not run' : fail ? 'blocked' : 'passed (simulated)'}</dd>
			<dt>Published</dt>
			<dd>{published ? 'on this page only' : 'no'}</dd>
			<dt>Scheduler</dt>
			<dd>none: nothing runs in the background for a simulation</dd>
		</dl>,
	][step];
	/* eslint-enable react/jsx-key */
	return (
		<>
			<button type="button" className={s.back} onClick={exit}>
				‹ Data operations
			</button>
			<section className={s.guide} aria-label="Simulated tutorial">
				<div className={s.cardHead}>
					<span className={s.guideTitle}>
						Simulated tutorial · {p.title} · {step + 1} of {STEPS.length}
					</span>
					<button type="button" className={s.link} onClick={exit}>
						End the tutorial
					</button>
				</div>
				<ol className={s.guideBar}>
					{STEPS.map((x, i) => (
						<li
							key={x}
							className={i === step ? s.guideOn : i < step ? s.guideDone : ''}
						>
							{x}
						</li>
					))}
				</ol>
				<p className={s.p}>{GUIDE[step]}</p>
				<p className={s.cardSub}>
					Nothing here is real: the endpoint does not exist, nothing is connected, run or
					published.
				</p>
			</section>
			<section className={s.card}>
				<div className={s.cardHead}>
					<h3 className={s.cardTitle}>{STEPS[step]}</h3>
					{sim}
				</div>
				{body}
				<div className={s.actions} style={{ justifyContent: 'space-between' }}>
					<button
						type="button"
						className={s.secondary}
						disabled={step === 0}
						onClick={() => setStep(step - 1)}
					>
						Back
					</button>
					{step < STEPS.length - 1 ? (
						<button
							type="button"
							className={s.primary}
							onClick={() => setStep(step + 1)}
						>
							Next: {STEPS[step + 1]}
						</button>
					) : (
						<button type="button" className={s.primary} onClick={exit}>
							Finish
						</button>
					)}
				</div>
			</section>
		</>
	);
}
