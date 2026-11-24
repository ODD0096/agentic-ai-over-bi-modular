'use client';

/* A module's agents (owner, 20 Nov 2026: "de agents zijn niet gelijk"): the one list the API builds
   (agents_registry.module_roster) that the feature table and the Agent Store read too — one agent per feature, the
   agents across the module and its helpers, each a person of their own, then the deprecated ones apart. Runs, tokens
   and cost over 30 days come from ai_agent_run; the cost is derived from tokens × the configured price, which the ⓘ
   on the figure states. No runs with tokens: "not recorded", never a zero. */

import type { ReactNode } from 'react';
import { AgentAvatar } from '@/components/personal/agents';
import styles from './admin.module.css';

export type Usage = {
	runs_30d: number;
	failed_30d: number;
	tokens_30d: number | null;
	input_tokens_30d: number | null;
	output_tokens_30d: number | null;
	cost_30d_usd: number | null;
	cost_basis: string;
	last_run: string | null;
};
export type RosterAgent = Usage & {
	key: string;
	ids: string[];
	person: string | null;
	figure: string | null;
	title: string;
	role: string;
	kind: 'feature' | 'across' | 'helper' | 'deprecated' | 'coming_soon';
	derived?: boolean;
	source?: string | null;
	feature_code: string | null;
	feature_name: string | null;
	authority: string;
	status: string;
};
export type Roster = {
	agents: RosterAgent[];
	coming_soon?: RosterAgent[];
	deprecated: RosterAgent[];
	total: Usage;
};

const n = (x: number) => x.toLocaleString('en-GB');
const usd = (x: number) =>
	x.toLocaleString('en-GB', {
		style: 'currency',
		currency: 'USD',
		minimumFractionDigits: 2,
		maximumFractionDigits: x < 1 ? 4 : 2,
	});

export function UsageCells({ u }: { u: Usage }) {
	return (
		<>
			<td>{n(u.runs_30d)}</td>
			<td
				title={
					u.tokens_30d === null
						? 'No run in the last 30 days recorded token counts'
						: `Input ${n(u.input_tokens_30d ?? 0)} · output ${n(u.output_tokens_30d ?? 0)}`
				}
			>
				{u.tokens_30d === null ? (
					<span className={styles.muted}>not recorded</span>
				) : (
					n(u.tokens_30d)
				)}
			</td>
			<td title={u.cost_basis}>
				{u.cost_30d_usd === null ? (
					<span className={styles.muted}>not recorded</span>
				) : (
					<>
						{usd(u.cost_30d_usd)} <span aria-label={u.cost_basis}>ⓘ</span>
					</>
				)}
			</td>
		</>
	);
}

const KIND: Record<RosterAgent['kind'], string> = {
	feature: 'Feature agent',
	across: 'Across the module',
	helper: 'Module helper',
	deprecated: 'Deprecated',
	coming_soon: 'Coming soon',
};

/** A face: a team figure, or one of the reference's studio portraits (portrait-NN) */
function Face({ figure }: { figure: string | null }) {
	if (!figure) return null;
	if (figure.startsWith('portrait-'))
		return (
			// eslint-disable-next-line @next/next/no-img-element -- a small static cut-out, as in the Agent Store
			<img
				src={`/agents/studio/${figure}-cut.webp`}
				alt=""
				width={36}
				height={36}
				style={{ borderRadius: 999, objectFit: 'cover' }}
			/>
		);
	return <AgentAvatar look={{ kind: 'figure', id: figure }} size={36} />;
}

function Rows({ rows }: { rows: RosterAgent[] }) {
	return (
		<>
			{rows.map((a) => (
				<tr key={a.key} data-agent={a.ids.join(' ')}>
					<td>
						<span className={styles.agentWho}>
							<Face figure={a.figure} />
							<span>
								<b data-no-translate>{a.person ?? a.title}</b>
								{a.person ? (
									<span className={styles.muted}> · {a.title}</span>
								) : null}
								<br />
								<span className={styles.muted}>{a.role}</span>
							</span>
						</span>
					</td>
					<td>
						{a.feature_code
							? `${a.feature_code} ${a.feature_name ?? ''}`
							: KIND[a.kind]}
					</td>
					<td>
						<span className={styles.tag}>{a.authority}</span>
					</td>
					<UsageCells u={a} />
				</tr>
			))}
		</>
	);
}

/** ``acrossOnly``: only the agents not placed on a feature (Admin → Modules lists a feature's agent in its feature's row,
    owner 20 Nov 2026: "still overlap"); the total stays the module's. */
export function ModuleRoster({
	roster,
	acrossOnly = false,
}: {
	roster: Roster;
	acrossOnly?: boolean;
}) {
	const head = (
		<thead>
			<tr>
				<th>Agent</th>
				<th>Feature</th>
				<th>May</th>
				<th>Runs (30 days)</th>
				<th>Tokens (30 days)</th>
				<th>Cost (30 days)</th>
			</tr>
		</thead>
	);
	return (
		<>
			<div className={styles.tableWrap}>
				<table className={styles.table} data-table="ai_agent_run">
					{head}
					<tbody>
						<Rows
							rows={
								acrossOnly
									? roster.agents.filter((a) => a.kind !== 'feature')
									: roster.agents
							}
						/>
					</tbody>
					<tfoot>
						<tr>
							<td colSpan={3}>
								<b>Module total</b>
							</td>
							<UsageCells u={roster.total} />
						</tr>
					</tfoot>
				</table>
			</div>
			{(roster.coming_soon ?? []).length > 0 && (
				<details>
					<summary className={styles.muted}>
						Coming soon ({roster.coming_soon!.length}) · the agents of the features that
						have none yet; they cannot be switched on or run
					</summary>
					<div className={styles.tableWrap}>
						<table className={styles.table}>
							<tbody>
								{roster.coming_soon!.map((a) => (
									<tr key={a.key}>
										<td>
											<span className={styles.agentWho}>
												<Face figure={a.figure} />
												<span>
													<b data-no-translate>{a.person}</b>
													<span className={styles.muted}>
														{' '}
														· {a.title}
													</span>
													<br />
													<span className={styles.muted}>
														{a.role}
														{a.derived
															? ' (derived: not in the reference)'
															: ''}
													</span>
												</span>
											</span>
										</td>
										<td>
											{a.feature_code} {a.feature_name ?? ''}
										</td>
										<td>
											<span className={styles.pill}>Coming soon</span>
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
				</details>
			)}
			{roster.deprecated.length > 0 && (
				<details>
					<summary className={styles.muted}>
						Deprecated agents ({roster.deprecated.length}) · listed for their history,
						no longer called
					</summary>
					<div className={styles.tableWrap}>
						<table className={styles.table}>
							{head}
							<tbody>
								<Rows rows={roster.deprecated} />
							</tbody>
						</table>
					</div>
				</details>
			)}
		</>
	);
}

/** A module's one agents table (owner, 20 Nov 2026: "merge the feature section into this, for all modules"): every
    feature with its agent (its face, name, title and what it does), what it may do and its use in the last 30 days,
    then the agents across the module; ``toggle`` is the feature's switch for the organisation. A feature without a
    built agent shows the agent named for it as coming soon, and no use. */
export function ModuleAgentsTable({
	features,
	roster,
	toggle,
	link,
}: {
	features: {
		code: string;
		name: string;
		agent: { name: string; role: string; soon?: boolean } | null;
	}[];
	roster: Roster | null;
	toggle?: (code: string) => ReactNode;
	link?: (name: string) => string;
}) {
	const byCode = (code: string) =>
		roster?.agents.find((a) => a.kind === 'feature' && a.feature_code === code) ??
		roster?.coming_soon?.find((a) => a.feature_code === code) ??
		null;
	const others = (roster?.agents ?? []).filter((a) => a.kind !== 'feature');
	const who = (
		figure: string | null,
		name: string,
		title: string | null,
		what: string | null,
	) => {
		const inner = (
			<span className={styles.agentWho}>
				{figure ? (
					<Face figure={figure} />
				) : (
					<span className={styles.agentInitial} aria-hidden>
						{name.charAt(0).toUpperCase()}
					</span>
				)}
				<span>
					<b data-no-translate>{name}</b>
					{title ? <span className={styles.muted}> · {title}</span> : null}
					{what ? (
						<>
							<br />
							<span className={styles.muted}>{what}</span>
						</>
					) : null}
				</span>
			</span>
		);
		return link ? (
			<a
				href={link(name)}
				className={styles.agentLink}
				title={`Open ${name}'s passport in the Agent Store`}
			>
				{inner}
			</a>
		) : (
			inner
		);
	};
	return (
		<div className={styles.tableWrap}>
			<table className={styles.table} data-table="ai_agent_run">
				<thead>
					<tr>
						<th>Agent</th>
						<th>Feature</th>
						<th>May</th>
						<th>Runs (30 days)</th>
						<th>Tokens (30 days)</th>
						<th>Cost (30 days)</th>
						{toggle ? <th>For the organisation</th> : null}
					</tr>
				</thead>
				<tbody>
					{features.map((f) => {
						const r = byCode(f.code);
						const soon = f.agent?.soon || r?.kind === 'coming_soon';
						return (
							<tr key={`f-${f.code}`} data-feature={f.code}>
								<td>
									{f.agent || r ? (
										who(
											r?.figure ?? null,
											r?.person ?? f.agent?.name ?? r?.title ?? '',
											r?.person ? r.title : (f.agent?.role ?? null),
											r?.role ?? null,
										)
									) : (
										<span className={styles.muted}>No agent yet</span>
									)}
								</td>
								<td>
									{f.code} {f.name}
									{soon ? (
										<>
											<br />
											<span className={styles.tag}>Coming soon</span>
										</>
									) : null}
								</td>
								<td>
									{r && !soon ? (
										<span className={styles.tag}>{r.authority}</span>
									) : null}
								</td>
								{r && !soon ? (
									<UsageCells u={r} />
								) : (
									<>
										<td />
										<td />
										<td />
									</>
								)}
								{toggle ? <td>{toggle(f.code)}</td> : null}
							</tr>
						);
					})}
					{others.map((a) => (
						<tr key={a.key} data-agent={a.ids.join(' ')}>
							<td>
								{who(
									a.figure,
									a.person ?? a.title,
									a.person ? a.title : null,
									a.role,
								)}
							</td>
							<td>{KIND[a.kind]}</td>
							<td>
								<span className={styles.tag}>{a.authority}</span>
							</td>
							<UsageCells u={a} />
							{toggle ? <td /> : null}
						</tr>
					))}
				</tbody>
				{roster ? (
					<tfoot>
						<tr>
							<td colSpan={3}>
								<b>Module total</b>
							</td>
							<UsageCells u={roster.total} />
							{toggle ? <td /> : null}
						</tr>
					</tfoot>
				) : null}
			</table>
		</div>
	);
}
