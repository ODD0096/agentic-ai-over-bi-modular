'use client';

/* Personalization: the one agent (its 3D figure, name and instructions), how it answers (the reader's
   settings), its skills (built-in and uploaded SKILL.md), who you are, how the chat draws answers, and
   what it remembers (Memory, MEM-01..05). */

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { AGENT_FIGURES, AgentAvatar, DEFAULT_AGENT_LOOK, figureName, type AgentLook } from '@/components/personal/agents';
import { DIALECTS, figureVoice, type Dialect } from '@/lib/voice/dialect';
import { refreshPersonal, usePersonal, type Personal, type Settings, type Skill, type Thresholds } from '@/lib/personal/usePersonal';
import { MorningBriefPrompt } from '@/components/work/MorningBriefPrompt';
import styles from './personal.module.css';

type Memory = {
	id: number;
	scope: 'personal' | 'business';
	text: string;
	kind: 'chart' | 'format' | 'focus' | 'about' | 'other';
	value: string;
	applies_to: string[];
	enabled: boolean;
	status: 'active' | 'pending';
	source: string;
	sensitive?: boolean;
	applied_count: number;
	last_applied_at: string | null;
};
type Memories = { personal: Memory[]; business: Memory[]; can_manage_business: boolean };

const KIND_LABEL: Record<Memory['kind'], string> = { chart: 'Chart type', format: 'Format', focus: 'Focus', about: 'About you', other: 'Other' };
const MEM_TARGETS = [
	['chat', 'Chat'],
	['visuals', 'Visuals'],
	['insights', 'AI Insights'],
	['reports', 'Reports'],
] as const;
const SKILL_TARGETS = [
	['chat', 'Chat'],
	['insights', 'AI Insights'],
	['report', 'Reports'],
	['canvas', 'Canvas'],
] as const;

/** Each setting: its label, what it does, and the label of every option. */
const SETTING_UI: { group: string; items: { key: keyof Settings; label: string; hint?: string; options: Record<string, string> }[] }[] = [
	{
		group: 'Voice',
		items: [
			{ key: 'tone', label: 'Tone of voice', options: { business: 'Businesslike', friendly: 'Friendly', formal: 'Formal', direct: 'Direct' } },
			{ key: 'length', label: 'Answer length', options: { short: 'Short', normal: 'Normal', extended: 'Extended' } },
			{ key: 'detail', label: 'Level of detail', options: { executive: 'Executive', professional: 'Professional', expert: 'Expert' } },
			{ key: 'stance', label: 'Opinions and recommendations', options: { descriptive: 'Descriptive', advisory: 'Advisory' } },
			{ key: 'summary_top', label: 'Summary at the top', options: { always: 'Always', optional: 'Optional', never: 'Never' } },
			{ key: 'prefer_tables', label: 'Prefer tables', options: { true: 'Yes', false: 'No' } },
		],
	},
	{
		group: 'Figures',
		items: [
			{ key: 'chart', label: 'Favourite chart', hint: 'A chart type you tell the agent in the chat wins over this.', options: { auto: 'Automatic', bar: 'Bar', line: 'Line', area: 'Area', pie: 'Pie', table: 'Table' } },
			{
				key: 'period',
				label: 'Default period',
				hint: 'The data is month-end: 7 and 30 days read the last month, 90 days the last three month-ends. Used when a question names no period, and as the dashboard’s start.',
				options: { '7d': '7 days', '30d': '30 days', '90d': '90 days', ytd: 'YTD' },
			},
		],
	},
	{
		group: 'Research',
		items: [
			{ key: 'research', label: 'Research depth', hint: 'Extended cross-checks a figure with a second breakdown and names the drivers.', options: { quick: 'Quick', standard: 'Standard', extended: 'Extended' } },
			{ key: 'web_search', label: 'Web search', hint: 'Allowed lets the agent search the web when you ask it in a canvas page; answers about the bank always come from the bank’s data.', options: { allowed: 'Allowed', limited: 'Limited' } },
		],
	},
];
const CURRENCIES = ['USD', 'EUR', 'AED', 'SAR', 'QAR', 'KWD', 'BHD', 'OMR', 'EGP', 'MAD', 'JOD'];
const THRESHOLD_UI: { key: keyof Thresholds; label: string }[] = [
	{ key: 'stage3_critical', label: 'Stage 3 share · Critical from' },
	{ key: 'stage3_high', label: 'Stage 3 share · High from' },
	{ key: 'stage3_medium', label: 'Stage 3 share · Medium from' },
	{ key: 'growth_weak', label: 'ECL growth · Weak from' },
	{ key: 'growth_watch', label: 'ECL growth · Needs improvement from' },
];

async function send(path: string, method: string, body?: unknown) {
	const res = await fetch(`/api/me/${path}`, {
		method,
		headers: { 'Content-Type': 'application/json' },
		body: body === undefined ? undefined : JSON.stringify(body),
	});
	if (!res.ok) {
		const d = (await res.json().catch(() => ({}))) as { detail?: unknown };
		throw new Error(typeof d.detail === 'string' ? d.detail : `The change was not saved (${res.status})`);
	}
	return res.json();
}

const TABS = [
	{ id: 'agent', label: 'Agent' },
	{ id: 'settings', label: 'How it answers' },
	{ id: 'skills', label: 'Skills' },
	{ id: 'about', label: 'About you' },
	{ id: 'answers', label: 'Visuals' },
	{ id: 'memory', label: 'Memory' },
	{ id: 'brief', label: 'Morning brief' },
];
const subscribeHash = (on: () => void) => {
	window.addEventListener('hashchange', on);
	return () => window.removeEventListener('hashchange', on);
};
const readHash = () => window.location.hash.slice(1);

export function PersonalView() {
	const personal = usePersonal();
	const [mems, setMems] = useState<Memories | null>(null);
	const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

	const loadMems = useCallback(() => {
		fetch('/api/me/memories', { cache: 'no-store' })
			.then((r) => (r.ok ? (r.json() as Promise<Memories>) : null))
			.then(setMems)
			.catch(() => setMems(null));
	}, []);
	useEffect(() => {
		loadMems();
	}, [loadMems]);

	const hash = useSyncExternalStore(subscribeHash, readHash, () => '');
	const tab = TABS.some((t) => t.id === hash) ? hash : hash === 'tools' ? 'settings' : 'agent';
	const done = (text: string) => setMsg({ ok: true, text });
	const fail = (e: unknown) => setMsg({ ok: false, text: e instanceof Error ? e.message : 'The change was not saved' });

	if (!personal) {
		return (
			<div className={styles.page}>
				<div className={styles.inner}>
					<p className={styles.muted}>Loading your personalisation…</p>
				</div>
			</div>
		);
	}

	const section = (() => {
		switch (tab) {
			case 'settings':
				return <SettingsSection personal={personal} onDone={done} onError={fail} />;
			case 'skills':
				return <SkillsSection personal={personal} onDone={done} onError={fail} />;
			case 'about':
				return <AboutYou personal={personal} onSaved={() => done('About you: saved.')} onError={fail} />;
			case 'answers':
				return <RendererSection personal={personal} onDone={done} onError={fail} />;
			case 'memory':
				return <MemorySection personal={personal} mems={mems} reload={loadMems} onDone={done} onError={fail} />;
			case 'brief':
				return (
					<section id="brief" className={styles.section}>
						<h2 className={styles.h2}>Morning brief agent</h2>
						<p className={styles.muted}>
							The agent that writes your Morning brief on the AI Cockpit. Change its prompt here; every save is a new
							version you can go back to.
						</p>
						<MorningBriefPrompt mode="me" onDone={done} onError={fail} />
					</section>
				);
			default:
				return <AgentSection personal={personal} onDone={done} onError={fail} />;
		}
	})();

	return (
		<div className={styles.page}>
			<div className={styles.inner}>
				<header className={styles.top}>
					<div>
						<h1 className={styles.h1}>Personalization</h1>
						<p className={styles.sub}>Your agent, how it answers, its skills, what it remembers about you and your Morning brief.</p>
					</div>
				</header>
				{msg && (
					<p className={msg.ok ? styles.okMsg : styles.errMsg} role="status">
						{msg.text}
					</p>
				)}
				{/* as ChatGPT's settings: the parts on the left, one part at a time on the right */}
				<div className={styles.settingsShell}>
					<nav className={styles.tabList} aria-label="Personalization">
						{TABS.map((t) => (
							<a key={t.id} href={`#${t.id}`} className={tab === t.id ? styles.tabOn : styles.tabItem} aria-current={tab === t.id ? 'page' : undefined}>
								{t.label}
							</a>
						))}
					</nav>
					<div className={styles.tabPanel}>{section}</div>
				</div>
			</div>
		</div>
	);
}

type SectionProps = { personal: Personal; onDone: (t: string) => void; onError: (e: unknown) => void };

function AgentSection({ personal, onDone, onError }: SectionProps) {
	const a = personal.agent;
	const name = a.name;
	const [look, setLook] = useState<AgentLook>(a.look ?? DEFAULT_AGENT_LOOK);
	const [instructions, setInstructions] = useState(a.instructions);
	const [memoryAllowed, setMemoryAllowed] = useState(a.memory_allowed);
	const [busy, setBusy] = useState(false);
	const [err, setErr] = useState<string | null>(null);
	const file = useRef<HTMLInputElement>(null);

	const upload = (f: File | undefined) => {
		setErr(null);
		if (!f) return;
		if (!f.type.startsWith('image/') || f.size > 2_000_000) return setErr('Choose an image of at most 2 MB.');
		const img = new Image();
		img.onload = () => {
			const c = document.createElement('canvas');
			c.width = c.height = 256;
			const s = Math.min(img.width, img.height);
			c.getContext('2d')!.drawImage(img, (img.width - s) / 2, (img.height - s) / 2, s, s, 0, 0, 256, 256);
			setLook({ kind: 'upload', src: c.toDataURL('image/webp', 0.86) });
			URL.revokeObjectURL(img.src);
		};
		img.onerror = () => setErr('This file could not be read as an image.');
		img.src = URL.createObjectURL(f);
	};

	const save = () => {
		setBusy(true);
		send('agent', 'PUT', { name: name.trim() || a.name, look, instructions, memory_allowed: memoryAllowed })
			.then(() => refreshPersonal())
			.then(() => onDone('Your agent: saved.'))
			.catch(onError)
			.finally(() => setBusy(false));
	};

	return (
		<section id="agent" className={styles.section}>
			<h2 className={styles.h2}>Your agent</h2>
			<p className={styles.muted}>One agent answers in the chat, writes the AI Insights and the reports, and works with you in canvas pages.</p>
			<div className={styles.agentGrid}>
				<div className={styles.stage}>
					<AgentAvatar look={look} size={220} whole />
					<b data-no-translate>{a.name}</b>
					<small>{figureName(look)}</small>
				</div>
				<div className={styles.form}>
					<label>
						<span>Name</span>
						{/* everyone's chat agent is the Chief of Staff (owner, 13 Nov 2026); its look and instructions stay yours */}
						<input value={a.name} readOnly aria-readonly="true" title="Everyone's agent is the Chief of Staff" />
					</label>
					<div>
						<span className={styles.fieldLabel}>Look</span>
						<div className={styles.figures} role="radiogroup" aria-label="Look">
							<button type="button" className={styles.figAdd} onClick={() => file.current?.click()} aria-label="Use your own picture" title="Use your own picture">
								<span aria-hidden>＋</span>
							</button>
							<input ref={file} type="file" accept="image/*" hidden onChange={(e) => upload(e.target.files?.[0])} />
							{AGENT_FIGURES.map((f) => {
								const on = look.kind === 'figure' && 'id' in look && look.id === f.id;
								return (
									<button
										key={f.id}
										type="button"
										role="radio"
										aria-checked={on}
										aria-label={`${f.name}: ${f.note}`}
										title={`${f.name} · ${f.note}`}
										className={on ? styles.figOn : styles.fig}
										onClick={() => setLook({ kind: 'figure', id: f.id })}
									>
										<AgentAvatar look={{ kind: 'figure', id: f.id }} size={64} whole />
									</button>
								);
							})}
						</div>
						{err && <p className={styles.errSmall}>{err}</p>}
					</div>
					<VoiceRow personal={personal} look={look} onDone={onDone} onError={onError} />
					<label>
						<span>Custom instructions</span>
						<textarea
							rows={3}
							maxLength={2000}
							value={instructions}
							placeholder="e.g. Always name the country first. Call the GCC book 'the Gulf book'."
							onChange={(e) => setInstructions(e.target.value)}
						/>
					</label>
					<label className={styles.check}>
						<input type="checkbox" checked={memoryAllowed} onChange={(e) => setMemoryAllowed(e.target.checked)} />
						<span>May use what is remembered about you</span>
					</label>
					<div>
						<button type="button" className={styles.primary} onClick={save} disabled={busy}>
							{busy ? 'Saving…' : 'Save agent'}
						</button>
					</div>
				</div>
			</div>
		</section>
	);
}

/** How the agent sounds in voice mode: its dialect and voice follow the figure unless chosen here. */
function VoiceRow({ personal, look, onDone, onError }: SectionProps & { look: AgentLook }) {
	const fig = figureVoice(look);
	const set = (key: 'dialect' | 'voice_gender', value: string) =>
		send('profile', 'PUT', { settings: { [key]: value } })
			.then(() => refreshPersonal())
			.then(() => onDone('Voice: saved.'))
			.catch(onError);
	return (
		<div className={styles.voiceRow}>
			<span className={styles.fieldLabel}>Voice</span>
			<div className={styles.voiceSelects}>
				<label>
					<span>Dialect</span>
					<select className={styles.select} value={personal.settings.dialect} onChange={(e) => set('dialect', e.target.value)}>
						<option value="auto">Automatic: {DIALECTS[fig.dialect].label}</option>
						{(Object.keys(DIALECTS) as Dialect[]).map((d) => (
							<option key={d} value={d}>
								{DIALECTS[d].label}
							</option>
						))}
					</select>
				</label>
				<label>
					<span>Voice</span>
					<select className={styles.select} value={personal.settings.voice_gender} onChange={(e) => set('voice_gender', e.target.value)}>
						<option value="auto">Automatic: {fig.gender === 'female' ? 'female' : 'male'}</option>
						<option value="male">Male</option>
						<option value="female">Female</option>
					</select>
				</label>
			</div>
			<small className={styles.muted}>In Arabic, your agent speaks this dialect in voice mode; written answers stay in standard Arabic.</small>
		</div>
	);
}

function Seg({ label, value, options, onPick }: { label: string; value: string; options: Record<string, string>; onPick: (v: string) => void }) {
	return (
		<div className={styles.seg} role="radiogroup" aria-label={label}>
			{Object.entries(options).map(([id, l]) => (
				<button key={id} type="button" role="radio" aria-checked={value === id} className={value === id ? styles.segOn : styles.segBtn} onClick={() => onPick(id)}>
					{l}
				</button>
			))}
		</div>
	);
}

function SettingsSection({ personal, onDone, onError }: SectionProps) {
	const s = personal.settings;
	const set = (key: keyof Settings, raw: string) => {
		const value = key === 'prefer_tables' || key.startsWith('tool_') ? raw === 'true' : raw;
		send('profile', 'PUT', { settings: { [key]: value } })
			.then(() => refreshPersonal())
			.then(() => onDone('Saved.'))
			.catch(onError);
	};
	return (
		<section id="settings" className={styles.section}>
			<h2 className={styles.h2}>How it answers</h2>
			{SETTING_UI.map((g) => (
				<div key={g.group} className={styles.settingGroup}>
					<h3 className={styles.h3}>{g.group}</h3>
					{g.items.map((it) => (
						<div key={it.key} className={styles.settingRow}>
							<div className={styles.settingText}>
								<b>{it.label}</b>
								{it.hint && <small>{it.hint}</small>}
							</div>
							<Seg label={it.label} value={String(s[it.key])} options={it.options} onPick={(v) => set(it.key, v)} />
						</div>
					))}
					{g.group === 'Figures' && <CurrencyRow personal={personal} onPick={(c) => set('currency', c)} onDone={onDone} onError={onError} />}
				</div>
			))}
			<RiskRow personal={personal} onDone={onDone} onError={onError} />
			<ToolsGroup personal={personal} onPick={set} />
		</section>
	);
}

/** What the agent may do when it carries out a task for you (Tasks); web search is the Research setting. */
const TOOL_UI: { key: keyof Settings; label: string; hint: string }[] = [
	{ key: 'tool_sql', label: 'Run SQL queries', hint: 'Read-only queries on the ECL data; nothing is ever changed.' },
	{ key: 'tool_reports', label: 'Generate reports', hint: 'PowerPoint, Word and Excel files from what it found.' },
	{ key: 'tool_email', label: 'Prepare emails', hint: 'Drafts you review and send yourself; the agent never sends.' },
	{ key: 'tool_plugins', label: 'Use plugins', hint: 'Read from the SharePoint, Outlook or Gmail accounts you connected.' },
	{ key: 'tool_canvas', label: 'Write pages', hint: 'Put its report on a page in your spaces.' },
];

function ToolsGroup({ personal, onPick }: { personal: Personal; onPick: (key: keyof Settings, v: string) => void }) {
	const s = personal.settings;
	return (
		<div className={styles.settingGroup} id="tools">
			<h3 className={styles.h3}>Agent tools</h3>
			{TOOL_UI.map((t) => (
				<div key={t.key} className={styles.settingRow}>
					<div className={styles.settingText}>
						<b>{t.label}</b>
						<small>{t.hint}</small>
					</div>
					<label className={styles.toggle}>
						<input type="checkbox" role="switch" checked={!!s[t.key]} onChange={(e) => onPick(t.key, String(e.target.checked))} aria-label={t.label} />
						<span aria-hidden />
					</label>
				</div>
			))}
			<div className={styles.settingRow}>
				<div className={styles.settingText}>
					<b>Search the web</b>
					<small>Set under Research: web search allowed or limited.</small>
				</div>
				<label className={styles.toggle}>
					<input
						type="checkbox"
						role="switch"
						checked={s.web_search === 'allowed'}
						onChange={(e) => onPick('web_search', e.target.checked ? 'allowed' : 'limited')}
						aria-label="Search the web"
					/>
					<span aria-hidden />
				</label>
			</div>
		</div>
	);
}

function CurrencyRow({ personal, onPick, onDone, onError }: SectionProps & { onPick: (c: string) => void }) {
	const [edit, setEdit] = useState<string | null>(null);
	const [rate, setRate] = useState('');
	const [source, setSource] = useState('');
	const [asOf, setAsOf] = useState('');
	const r = personal.rates;
	return (
		<div className={styles.settingRow}>
			<div className={styles.settingText}>
				<b>Display currency</b>
				<small>
					The data is in USD. {personal.money.currency !== 'USD' ? `Shown in ${personal.money.currency} at ${personal.money.rate} (${personal.money.source}).` : 'Gulf currencies use their official peg; others need a rate an administrator sets.'}
				</small>
			</div>
			<div className={styles.ccyWrap}>
				<select aria-label="Display currency" value={personal.settings.currency} onChange={(e) => onPick(e.target.value)} className={styles.select}>
					{CURRENCIES.map((c) => (
						<option key={c} value={c} disabled={c !== 'USD' && !r[c]}>
							{c}
							{c !== 'USD' && !r[c] ? ' — rate needed' : r[c] ? ` · ${r[c].rate}` : ''}
						</option>
					))}
				</select>
				{personal.is_admin && (
					<button type="button" className={styles.link} onClick={() => setEdit(edit ? null : 'EUR')}>
						Set a rate
					</button>
				)}
			</div>
			{edit && (
				<form
					className={styles.rateForm}
					onSubmit={(e) => {
						e.preventDefault();
						send(`fx/${edit}`, 'PUT', { rate: Number(rate), source, as_of: asOf })
							.then(() => refreshPersonal())
							.then(() => {
								setEdit(null);
								onDone(`${edit}: rate saved.`);
							})
							.catch(onError);
					}}
				>
					<select aria-label="Currency" value={edit} onChange={(e) => setEdit(e.target.value)} className={styles.select}>
						{['EUR', 'KWD', 'EGP', 'MAD'].map((c) => (
							<option key={c}>{c}</option>
						))}
					</select>
					<input aria-label="Rate per USD" placeholder="Per 1 USD" inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} />
					<input aria-label="Source" placeholder="Source, e.g. ECB reference rate" value={source} onChange={(e) => setSource(e.target.value)} />
					<input aria-label="As of" type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} />
					<button type="submit" className={styles.primarySm} disabled={!(Number(rate) > 0) || source.length < 3 || !asOf}>
						Save rate
					</button>
				</form>
			)}
		</div>
	);
}

function RiskRow({ personal, onDone, onError }: SectionProps) {
	const policy = personal.settings.risk_policy;
	const base = policy === 'personal' ? personal.thresholds : personal.org_thresholds;
	const [vals, setVals] = useState<Record<string, string>>(() => Object.fromEntries(THRESHOLD_UI.map((t) => [t.key, String(+(base[t.key] * 100).toFixed(2))])));
	const save = (path: string, body: unknown, text: string) =>
		send(path, 'PUT', body)
			.then(() => refreshPersonal())
			.then(() => onDone(text))
			.catch(onError);
	const asFractions = () => Object.fromEntries(THRESHOLD_UI.map((t) => [t.key, Number(vals[t.key]) / 100]));
	return (
		<div className={styles.settingGroup}>
			<h3 className={styles.h3}>Risk</h3>
			<div className={styles.settingRow}>
				<div className={styles.settingText}>
					<b>Risk thresholds</b>
					<small>Decide the risk badges on the dashboard and what the AI Insights call critical.</small>
				</div>
				<Seg
					label="Risk thresholds"
					value={policy}
					options={{ organisation: 'Organisation policy', personal: 'My own' }}
					onPick={(v) => save('profile', { settings: { risk_policy: v } }, 'Saved.')}
				/>
			</div>
			{(policy === 'personal' || personal.is_admin) && (
				<div className={styles.thresholds}>
					{THRESHOLD_UI.map((t) => (
						<label key={t.key}>
							<span>{t.label}</span>
							<span className={styles.pct}>
								<input inputMode="decimal" value={vals[t.key]} onChange={(e) => setVals((v) => ({ ...v, [t.key]: e.target.value }))} />%
							</span>
						</label>
					))}
					<div className={styles.thresholdActions}>
						{policy === 'personal' && (
							<button type="button" className={styles.primarySm} onClick={() => save('profile', { thresholds: asFractions() }, 'Your thresholds: saved.')}>
								Save my thresholds
							</button>
						)}
						{personal.is_admin && policy === 'organisation' && (
							<button type="button" className={styles.primarySm} onClick={() => save('policy', asFractions(), 'Organisation policy: saved.')}>
								Save organisation policy
							</button>
						)}
					</div>
				</div>
			)}
		</div>
	);
}

function SkillsSection({ personal, onDone, onError }: SectionProps) {
	const [open, setOpen] = useState<string | null>(null);
	const [adding, setAdding] = useState(false);
	const file = useRef<HTMLInputElement>(null);
	const act = (p: Promise<unknown>, text: string) =>
		p
			.then(() => refreshPersonal())
			.then(() => onDone(text))
			.catch(onError);
	const uploadMd = (f: File | undefined) => {
		if (!f) return;
		if (f.size > 20_000) return onError(new Error('A SKILL.md can be at most 20 KB.'));
		f.text().then((text) => act(send('skills/upload', 'POST', { text, filename: f.name }), `Skill "${f.name}" added.`));
	};
	return (
		<section id="skills" className={styles.section}>
			<div className={styles.sectionHead}>
				<div>
					<h2 className={styles.h2}>Skills</h2>
					<p className={styles.muted}>
						What your agent knows how to do. Each skill applies to the chat, the AI Insights, reports or canvas pages. Upload a SKILL.md: a front matter with
						<code> name</code>, <code>description</code> and <code>applies_to</code>, then the instructions.
					</p>
				</div>
				<div className={styles.actions}>
					<button type="button" className={styles.ghost} onClick={() => setAdding((a) => !a)}>
						New skill
					</button>
					<button type="button" className={styles.primary} onClick={() => file.current?.click()}>
						Upload SKILL.md
					</button>
					<input ref={file} type="file" accept=".md,.markdown,.txt,text/markdown,text/plain" hidden onChange={(e) => uploadMd(e.target.files?.[0])} />
				</div>
			</div>
			{adding && (
				<SkillEditor
					skill={{ id: 'new', builtin_key: null, name: '', description: '', body: '', applies_to: ['chat'], enabled: true, source: 'own', default_body: null }}
					onSave={(s) =>
						act(send('skills', 'POST', s), 'Skill added.').then(() => setAdding(false))
					}
					onCancel={() => setAdding(false)}
				/>
			)}
			<ul className={styles.skillList}>
				{personal.skills.map((sk) => (
					<li key={sk.id} className={sk.enabled ? undefined : styles.memOff}>
						<div className={styles.skillHead}>
							<div className={styles.memMain}>
								<p>
									<b data-no-translate={sk.builtin_key ? undefined : ''}>{sk.name}</b>{' '}
									<em className={styles.tag}>{sk.source === 'built-in' ? 'Built-in' : sk.source === 'edited' ? 'Built-in, edited' : sk.source === 'uploaded' ? 'Uploaded' : 'Your own'}</em>
								</p>
								<span className={styles.meta}>
									<span data-no-translate={sk.builtin_key ? undefined : ''}>{sk.description}</span>
									<span>· {sk.applies_to.map((t) => SKILL_TARGETS.find(([k]) => k === t)?.[1] ?? t).join(', ')}</span>
								</span>
							</div>
							<div className={styles.memActions}>
								<label className={styles.switch}>
									<input type="checkbox" checked={sk.enabled} onChange={(e) => act(send(`skills/${sk.id}`, 'PATCH', { enabled: e.target.checked }), 'Saved.')} />
									<span>{sk.enabled ? 'On' : 'Off'}</span>
								</label>
								<button type="button" className={styles.ghostSm} onClick={() => setOpen(open === sk.id ? null : sk.id)}>
									{open === sk.id ? 'Close' : 'Edit'}
								</button>
								{sk.source === 'edited' && (
									<button type="button" className={styles.ghostSm} onClick={() => act(send(`skills/${sk.id}`, 'PATCH', { reset: true }), 'Reset to the built-in skill.')}>
										Reset
									</button>
								)}
								{!sk.builtin_key && (
									<button type="button" className={styles.dangerSm} onClick={() => act(send(`skills/${sk.id}`, 'DELETE'), 'Skill deleted.')}>
										Delete
									</button>
								)}
							</div>
						</div>
						{open === sk.id && (
							<SkillEditor
								skill={sk}
								onSave={(s) => act(send(`skills/${sk.id}`, 'PATCH', sk.builtin_key ? { body: s.body, applies_to: s.applies_to } : s), 'Skill saved.').then(() => setOpen(null))}
								onCancel={() => setOpen(null)}
							/>
						)}
					</li>
				))}
			</ul>
		</section>
	);
}

function SkillEditor({ skill, onSave, onCancel }: { skill: Skill; onSave: (s: { name: string; description: string; body: string; applies_to: string[] }) => void; onCancel: () => void }) {
	const [name, setName] = useState(skill.name);
	const [description, setDescription] = useState(skill.description);
	const [body, setBody] = useState(skill.body);
	const [targets, setTargets] = useState<string[]>(skill.applies_to);
	const builtin = !!skill.builtin_key;
	return (
		<div className={styles.skillEditor}>
			{!builtin && (
				<div className={styles.skillMeta}>
					<input aria-label="Skill name" placeholder="Name" value={name} maxLength={80} onChange={(e) => setName(e.target.value)} />
					<input aria-label="Description" placeholder="When the agent should use it" value={description} maxLength={300} onChange={(e) => setDescription(e.target.value)} />
				</div>
			)}
			<textarea aria-label="Instructions" className={styles.mono} rows={8} maxLength={12000} value={body} onChange={(e) => setBody(e.target.value)} />
			<span className={styles.targets} role="group" aria-label="Applies to">
				{SKILL_TARGETS.map(([t, l]) => (
					<label key={t} className={targets.includes(t) ? styles.chipOn : styles.chip}>
						<input type="checkbox" checked={targets.includes(t)} onChange={(e) => setTargets((cur) => (e.target.checked ? [...cur, t] : cur.filter((x) => x !== t)))} />
						{l}
					</label>
				))}
			</span>
			<div className={styles.actions}>
				<button type="button" className={styles.primarySm} disabled={!body.trim() || (!builtin && !name.trim()) || !targets.length} onClick={() => onSave({ name, description, body, applies_to: targets })}>
					Save skill
				</button>
				<button type="button" className={styles.ghostSm} onClick={onCancel}>
					Cancel
				</button>
			</div>
		</div>
	);
}

function AboutYou({ personal, onSaved, onError }: { personal: Personal; onSaved: () => void; onError: (e: unknown) => void }) {
	const [about, setAbout] = useState(personal.about);
	const [busy, setBusy] = useState(false);
	return (
		<section id="about" className={styles.section}>
			<h2 className={styles.h2}>About you</h2>
			<p className={styles.muted}>Who are you? Your agent uses this to pitch every answer, insight and report at the right level.</p>
			<textarea
				className={styles.about}
				rows={4}
				maxLength={1500}
				value={about}
				placeholder="e.g. I am the CFO. I look after margins and cash, and report to the board every quarter."
				onChange={(e) => setAbout(e.target.value)}
			/>
			<div>
				<button
					type="button"
					className={styles.primary}
					disabled={busy || about === personal.about}
					onClick={() => {
						setBusy(true);
						send('profile', 'PUT', { about })
							.then(() => refreshPersonal())
							.then(onSaved)
							.catch(onError)
							.finally(() => setBusy(false));
					}}
				>
					Save
				</button>
			</div>
		</section>
	);
}

function RendererSection({ personal, onDone, onError }: SectionProps) {
	return (
		<section id="answers" className={styles.section}>
			<h2 className={styles.h2}>Visuals</h2>
			<h3 className={styles.h3}>Chat answers</h3>
			<p className={styles.muted}>How the chat draws an answer with more than one figure. Custom dashboards always use standard pages.</p>
			<div className={styles.choices} role="radiogroup" aria-label="Chat answers">
				{(
					[
						['openui', 'Standard', 'Pages from a fixed set of checked components (cards, charts, tables). Fast and consistent.'],
						['oiu', 'Interactive', 'An interactive view written for each answer and drawn in a sandbox, with figures read from the answer.'],
					] as const
				).map(([id, name, text]) => (
					<button
						key={id}
						type="button"
						role="radio"
						aria-checked={personal.renderer === id}
						className={personal.renderer === id ? styles.choiceOn : styles.choice}
						onClick={() =>
							send('profile', 'PUT', { renderer: id })
								.then(() => refreshPersonal())
								.then(() => onDone(`Chat answers now use ${name}.`))
								.catch(onError)
						}
					>
						<b>{name}</b>
						<span>{text}</span>
					</button>
				))}
			</div>
			<SlidesGroup personal={personal} onDone={onDone} onError={onError} />
		</section>
	);
}

type DeckAgents = { codex: boolean; claude: boolean; slidepoise: boolean; error?: string };

/** Who makes the PowerPoint report: an AI agent with SlidePoise (and which agent and image tool), or the template. */
function SlidesGroup({ personal, onDone, onError }: SectionProps) {
	const s = personal.settings;
	const [agents, setAgents] = useState<DeckAgents | null>(null);
	useEffect(() => {
		let alive = true;
		fetch('/api/ecl-dashboard/report/ai-deck-agents', { cache: 'no-store' })
			.then((r) => (r.ok ? (r.json() as Promise<DeckAgents>) : null))
			.then((d) => alive && setAgents(d))
			.catch(() => alive && setAgents(null));
		return () => {
			alive = false;
		};
	}, []);
	const set = (key: 'slide_maker' | 'slide_agent' | 'slide_images', value: string) =>
		send('profile', 'PUT', { settings: { [key]: value } })
			.then(() => refreshPersonal())
			.then(() => onDone('Saved.'))
			.catch(onError);
	const ready = (k: 'codex' | 'claude') => (agents == null ? '' : agents[k] ? ' · ready on this Mac' : ' · not set up');
	return (
		<div className={styles.settingGroup} id="slides">
			<h3 className={styles.h3}>PowerPoint report</h3>
			<div className={styles.settingRow}>
				<div className={styles.settingText}>
					<b>Who makes the deck</b>
					<small>SlidePoise: an AI agent designs every slide and rebuilds it as editable PowerPoint (a few minutes). Template: the quick built-in layout.</small>
				</div>
				<Seg label="Who makes the deck" value={s.slide_maker} options={{ slidepoise: 'AI with SlidePoise', template: 'Template' }} onPick={(v) => set('slide_maker', v)} />
			</div>
			{s.slide_maker === 'slidepoise' && (
				<>
					<div className={styles.settingRow}>
						<div className={styles.settingText}>
							<b>Agent</b>
							<small>
								Runs on the Mac the app runs on, with your own login.{agents?.error ? ` ${agents.error}.` : ''}
								{agents && ` Codex${ready('codex')}; Claude Code${ready('claude')}.`}
							</small>
						</div>
						<Seg label="Agent" value={s.slide_agent} options={{ codex: 'Codex', claude: 'Claude Code' }} onPick={(v) => set('slide_agent', v)} />
					</div>
					<div className={styles.settingRow}>
						<div className={styles.settingText}>
							<b>Image generation</b>
							<small>The agent&apos;s own image tool (Codex has one built in), or an OpenAI or Gemini image tool connected to the agent. Every number in the deck is still checked against the data.</small>
						</div>
						<Seg label="Image generation" value={s.slide_images} options={{ agent: "Agent's own", openai: 'OpenAI', gemini: 'Gemini' }} onPick={(v) => set('slide_images', v)} />
					</div>
				</>
			)}
		</div>
	);
}

function MemorySection({ personal, mems, reload, onDone, onError }: SectionProps & { mems: Memories | null; reload: () => void }) {
	const setting = (body: Record<string, unknown>, text: string) =>
		send('profile', 'PUT', body)
			.then(() => refreshPersonal())
			.then(() => onDone(text))
			.catch(onError);

	return (
		<section id="memory" className={styles.section}>
			<h2 className={styles.h2}>Memory</h2>
			<p className={styles.muted}>
				What your agent remembers and applies. Personal memories are yours alone; business memories apply to everyone and only an administrator changes them.
			</p>
			<div className={styles.learnRow}>
				<span className={styles.label}>Learning from your messages</span>
				<Seg
					label="Learning from your messages"
					value={personal.learn_mode}
					options={{ off: 'Off', suggest: 'Suggest, I confirm', auto: 'Automatic' }}
					onPick={(v) => setting({ learn_mode: v }, 'Saved.')}
				/>
				<label className={styles.check}>
					<input type="checkbox" checked={personal.sensitive_confirm} onChange={(e) => setting({ sensitive_confirm: e.target.checked }, 'Saved.')} />
					<span>Always ask before remembering personal details</span>
				</label>
			</div>
			<AddMemory canBusiness={!!mems?.can_manage_business} onAdded={reload} onDone={onDone} onError={onError} />
			<MemoryList title="Personal" rows={mems?.personal ?? []} editable reload={reload} onError={onError} />
			<MemoryList title="Business" rows={mems?.business ?? []} editable={!!mems?.can_manage_business} reload={reload} onError={onError} />
			<DashboardRequests />
		</section>
	);
}

type DashboardRequest = { id: number; dashboard_id: number; no: number; prompt: string; kind: string; status: string; created_at: string; name: string };
const REQUEST_STATUS: Record<string, string> = { applied: 'Kept', pending: 'Waiting for your approval', rejected: 'Rejected', superseded: 'Replaced' };

/** The dashboard requests you made (stored with each dashboard version). The ones you kept shape the next dashboard. */
function DashboardRequests() {
	const [rows, setRows] = useState<DashboardRequest[] | null>(null);
	useEffect(() => {
		let alive = true;
		fetch('/api/ecl-dashboard/my-prompts', { cache: 'no-store' })
			.then((r) => (r.ok ? (r.json() as Promise<DashboardRequest[]>) : []))
			.then((d) => alive && setRows(d))
			.catch(() => alive && setRows([]));
		return () => {
			alive = false;
		};
	}, []);
	return (
		<div className={styles.memBlock}>
			<h3 className={styles.h3}>
				Dashboard requests <small>{rows?.length ?? 0}</small>
			</h3>
			<p className={styles.muted}>Your agent follows your five latest kept requests when it composes or changes a custom dashboard.</p>
			{rows && !rows.length ? (
				<p className={styles.muted}>No dashboard requests yet.</p>
			) : (
				<ul className={styles.memList}>
					{(rows ?? []).map((r) => (
						<li key={r.id}>
							<div className={styles.memMain}>
								<p>{r.prompt}</p>
								<span className={styles.meta}>
									<em className={styles.tag}>{REQUEST_STATUS[r.status] ?? r.status}</em>
									<span>
										{r.name} · version {r.no} · {new Date(r.created_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}
									</span>
								</span>
							</div>
						</li>
					))}
				</ul>
			)}
		</div>
	);
}

function AddMemory({ canBusiness, onAdded, onDone, onError }: { canBusiness: boolean; onAdded: () => void; onDone: (t: string) => void; onError: (e: unknown) => void }) {
	const [text, setText] = useState('');
	const [kind, setKind] = useState<Memory['kind']>('other');
	const [value, setValue] = useState('bar');
	const [scope, setScope] = useState<'personal' | 'business'>('personal');
	const [targets, setTargets] = useState<string[]>(MEM_TARGETS.map(([t]) => t));
	return (
		<form
			className={styles.add}
			onSubmit={(e) => {
				e.preventDefault();
				if (text.trim().length < 2) return;
				send('memories', 'POST', { scope, text: text.trim(), kind, value: kind === 'chart' ? value : '', applies_to: targets })
					.then(() => {
						setText('');
						onAdded();
						onDone('Memory added.');
					})
					.catch(onError);
			}}
		>
			<input aria-label="New memory" placeholder="Add a memory, e.g. Prefers bar charts for comparisons." value={text} maxLength={300} onChange={(e) => setText(e.target.value)} />
			<select aria-label="Kind" value={kind} onChange={(e) => setKind(e.target.value as Memory['kind'])}>
				{Object.entries(KIND_LABEL).map(([k, l]) => (
					<option key={k} value={k}>
						{l}
					</option>
				))}
			</select>
			{kind === 'chart' && (
				<select aria-label="Chart type" value={value} onChange={(e) => setValue(e.target.value)}>
					<option value="bar">Bar</option>
					<option value="line">Line</option>
					<option value="area">Area</option>
					<option value="pie">Pie</option>
					<option value="table">Table</option>
				</select>
			)}
			{canBusiness && (
				<select aria-label="Scope" value={scope} onChange={(e) => setScope(e.target.value as 'personal' | 'business')}>
					<option value="personal">Personal</option>
					<option value="business">Business</option>
				</select>
			)}
			<span className={styles.targets} role="group" aria-label="Applies to">
				{MEM_TARGETS.map(([t, l]) => (
					<label key={t} className={targets.includes(t) ? styles.chipOn : styles.chip}>
						<input type="checkbox" checked={targets.includes(t)} onChange={(e) => setTargets((cur) => (e.target.checked ? [...cur, t] : cur.filter((x) => x !== t)))} />
						{l}
					</label>
				))}
			</span>
			<button type="submit" className={styles.primary} disabled={text.trim().length < 2 || !targets.length}>
				Add
			</button>
		</form>
	);
}

function MemoryList({ title, rows, editable, reload, onError }: { title: string; rows: Memory[]; editable: boolean; reload: () => void; onError: (e: unknown) => void }) {
	const [editing, setEditing] = useState<number | null>(null);
	const [draft, setDraft] = useState('');
	const act = (m: Memory, method: string, body?: unknown) => send(`memories/${m.scope}/${m.id}`, method, body).then(reload).catch(onError);
	return (
		<div className={styles.memBlock}>
			<h3 className={styles.h3}>
				{title} <small>{rows.length}</small>
			</h3>
			{!rows.length ? (
				<p className={styles.muted}>Nothing remembered yet.</p>
			) : (
				<ul className={styles.memList}>
					{rows.map((m) => (
						<li key={`${m.scope}${m.id}`} className={!m.enabled ? styles.memOff : m.status === 'pending' ? styles.memPending : undefined}>
							<div className={styles.memMain}>
								{editing === m.id ? (
									<input className={styles.memEdit} value={draft} maxLength={300} onChange={(e) => setDraft(e.target.value)} autoFocus />
								) : (
									<p>{m.text}</p>
								)}
								<span className={styles.meta}>
									<em className={styles.tag}>
										{KIND_LABEL[m.kind]}
										{m.kind === 'chart' && m.value ? `: ${m.value}` : ''}
									</em>
									{m.status === 'pending' && <em className={styles.tagAsk}>Waiting for your yes</em>}
									{m.sensitive && <em className={styles.tagAsk}>Personal detail</em>}
									<span>Applies to {m.applies_to.join(', ')}</span>
									{m.applied_count > 0 && <span>· applied {m.applied_count}×</span>}
									<span>· {m.source === 'learned' ? 'learned from chat' : 'added by hand'}</span>
								</span>
							</div>
							{editable && (
								<div className={styles.memActions}>
									{m.status === 'pending' && (
										<button type="button" className={styles.primarySm} onClick={() => act(m, 'PATCH', { status: 'active' })}>
											Save
										</button>
									)}
									{editing === m.id ? (
										<button
											type="button"
											className={styles.ghostSm}
											onClick={() => {
												setEditing(null);
												if (draft.trim().length >= 2 && draft.trim() !== m.text) act(m, 'PATCH', { text: draft.trim() });
											}}
										>
											Done
										</button>
									) : (
										<button
											type="button"
											className={styles.ghostSm}
											onClick={() => {
												setEditing(m.id);
												setDraft(m.text);
											}}
										>
											Edit
										</button>
									)}
									<label className={styles.switch} title={m.enabled ? 'Switch off' : 'Switch on'}>
										<input type="checkbox" checked={m.enabled} onChange={(e) => act(m, 'PATCH', { enabled: e.target.checked })} />
										<span>{m.enabled ? 'On' : 'Off'}</span>
									</label>
									<button type="button" className={styles.dangerSm} onClick={() => act(m, 'DELETE')} aria-label={`Delete: ${m.text}`}>
										Delete
									</button>
								</div>
							)}
						</li>
					))}
				</ul>
			)}
		</div>
	);
}
