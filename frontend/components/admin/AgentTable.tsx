'use client';

/* The registered agents as a table (Admin → Modules lists a module's agents with it): module agents grouped under
   their module, each with what it may do and its runs over 30 days from ai_agent_run. The agent's person — a stable
   name and face from the agent figures — is `persona` (Admin → Agents uses it too). */

import { AGENT_FIGURES, AgentAvatar } from '@/components/personal/agents';
import styles from './admin.module.css';

const when = (iso: string) =>
	new Date(iso).toLocaleString('en-GB', {
		day: 'numeric',
		month: 'short',
		hour: '2-digit',
		minute: '2-digit',
	});

export type Agent = {
	id: string;
	name: string;
	purpose: string;
	feature: string;
	authority: 'read' | 'propose';
	scope: string;
	kind: 'default' | 'module';
	active: boolean;
	implemented: boolean;
	runs_in: string | null;
	/** active | deprecated (a deprecated agent is listed for its history and never called) */
	status?: 'active' | 'deprecated' | 'coming_soon';
	/** a coming-soon agent: the person's name, whether parts are derived, and its source in the specs */
	person?: string | null;
	derived?: boolean;
	source?: string | null;
	/** where the Agent Store lists it: the catalogue module and the feature's feature code (owner, 20 Nov 2026) */
	store_module?: string | null;
	store_feature?: string | null;
	model: string | null;
	runs_30d: number;
	failed_30d: number;
	/** null: no run in the last 30 days recorded token counts ("not recorded", never zero) */
	tokens_30d: number | null;
	/** derived from tokens × the configured price (cost_basis says so); null when not recorded */
	cost_30d_usd?: number | null;
	cost_basis?: string;
	/** the person its yaml declares (agents_registry: one unique person per agent) */
	figure?: string | null;
	/** the team agent this module agent is the runtime of: its runs count there, it is not listed apart */
	serves?: string | null;
	last_run: string | null;
};
/** A module agent's person (owner, 13 Nov 2026): a name and face from the agent figures, stable per agent id
    (the same agent is always the same person), so a module's agents read as a team. */
export function persona(id: string, figure?: string | null): (typeof AGENT_FIGURES)[number] {
	const declared = figure ? AGENT_FIGURES.find((f) => f.id === figure) : undefined;
	if (declared) return declared;
	let h = 0;
	for (const c of id) h = (h * 31 + c.charCodeAt(0)) >>> 0;
	return AGENT_FIGURES[h % AGENT_FIGURES.length]!;
}

/** The agents as a table; module agents grouped under their module, with whether the module is on. */
export function AgentTable({
	agents,
	table,
	grouped,
}: {
	agents: Agent[];
	table: string;
	grouped?: boolean;
}) {
	const groups = grouped
		? [...new Set(agents.map((a) => a.scope))].map((m) => ({
				module: m,
				title: agents.find((a) => a.scope === m)!.name.split(' — ')[0],
				on: agents.some((a) => a.scope === m && a.active),
				rows: agents.filter((a) => a.scope === m),
			}))
		: [{ module: '', title: '', on: true, rows: agents }];
	return (
		<div className={styles.tableWrap}>
			<table className={styles.table} data-table={table}>
				<thead>
					<tr>
						<th>Agent</th>
						<th>May</th>
						<th>Runs (30 days)</th>
						<th>Last run</th>
					</tr>
				</thead>
				{groups.map((g) => (
					<tbody key={g.module || 'default'}>
						{grouped && (
							<tr>
								<td colSpan={4}>
									<b>{g.title}</b>{' '}
									<span className={styles.tag} data-status={g.on ? 'on' : 'off'}>
										module {g.on ? 'on' : 'off'}
									</span>
								</td>
							</tr>
						)}
						{g.rows.map((a) => (
							<tr key={a.id} data-agent={a.id}>
								<td>
									{a.kind === 'module' ? (
										<span className={styles.agentWho}>
											<AgentAvatar
												look={{
													kind: 'figure',
													id: persona(a.id, a.figure).id,
												}}
												size={36}
											/>
											<span>
												<b data-no-translate>
													{persona(a.id, a.figure).name}
												</b>
												<span className={styles.muted}>
													{' · '}
													{grouped
														? (a.name.split(' — ')[1] ?? a.name)
														: a.name}
												</span>
											</span>
										</span>
									) : (
										<b>
											{grouped ? (a.name.split(' — ')[1] ?? a.name) : a.name}
										</b>
									)}
									{a.status === 'deprecated' ? (
										<span className={styles.down}>
											{' '}
											· deprecated with the legacy FP&amp;A screens, no longer
											called
										</span>
									) : !a.implemented ? (
										<span className={styles.down}>
											{' '}
											· not called by the platform yet
										</span>
									) : null}
									<br />
									<span className={styles.muted}>{a.purpose}</span>
									{a.runs_in && a.status !== 'deprecated' && (
										<>
											<br />
											<span className={styles.muted}>
												Runs in: {a.runs_in}
											</span>
										</>
									)}
								</td>
								<td>
									<span className={styles.tag}>{a.authority}</span>
								</td>
								<td>
									{a.runs_30d}
									{a.failed_30d > 0 && (
										<span className={styles.down}>
											{' '}
											· {a.failed_30d} failed
										</span>
									)}
								</td>
								<td className={styles.muted}>
									{a.last_run ? when(a.last_run) : 'Not yet'}
								</td>
							</tr>
						))}
					</tbody>
				))}
			</table>
		</div>
	);
}
