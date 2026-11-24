'use client';

/* The Morning brief agent's prompt with its versions (owner, 12 Nov 2026). `mode="me"`: the person's own prompt in
   Personalization — save as a new version, restore an old one (a new version with its text), or use the
   organisation default again. `mode="org"`: Admin → Morning brief — the organisation's default, the same versions,
   a note that is the audited reason. Versions are append-only in the API; nothing here edits or deletes one. */

import { useEffect, useState } from 'react';
import {
	briefApi,
	type EffectivePrompt,
	type Limits,
	type MyPromptView,
	type OrgPromptView,
	type PromptVersion,
} from './morningBriefApi';
import s from './morningBrief.module.css';
import { plainError } from '@/lib/failText';

const when = (iso: string) =>
	new Date(iso).toLocaleString(undefined, {
		day: 'numeric',
		month: 'short',
		year: 'numeric',
		hour: '2-digit',
		minute: '2-digit',
	});

const SOURCE = {
	me: {
		user: 'You use your own prompt',
		org: 'You use the organisation default',
		code: 'You use the standard prompt',
	},
	org: {
		user: '',
		org: 'Everyone without a prompt of their own uses this default',
		code: 'The organisation uses the standard prompt',
	},
};

function Versions({
	list,
	current,
	busy,
	onRestore,
}: {
	list: PromptVersion[];
	current: number | null;
	busy: boolean;
	onRestore?: (v: number) => void;
}) {
	if (!list.length) return <p className={s.source}>No versions yet.</p>;
	return (
		<ol className={s.versions}>
			{list.map((v) => (
				<li key={v.id} className={s.version}>
					<span className={s.vNo}>v{v.version}</span>
					<span className={s.vText}>
						<span>
							{v.note || (v.follows_default ? 'Follows the default' : 'No note')}
							{v.version === current ? (
								<span className={s.current}>In use</span>
							) : null}
						</span>
						<span>
							{when(v.created_at)} · {v.created_by_name}
							{v.follows_default ? ' · follows the default' : ''}
						</span>
					</span>
					{onRestore ? (
						<button
							type="button"
							className={s.secondary}
							disabled={busy || v.version === current}
							onClick={() => onRestore(v.version)}
						>
							Restore
						</button>
					) : (
						<span />
					)}
				</li>
			))}
		</ol>
	);
}

export function MorningBriefPrompt({
	mode,
	onDone,
	onError,
}: {
	mode: 'me' | 'org';
	onDone?: (text: string) => void;
	onError?: (e: unknown) => void;
}) {
	const [me, setMe] = useState<MyPromptView | null>(null);
	const [org, setOrg] = useState<OrgPromptView | null>(null);
	const [body, setBody] = useState('');
	const [note, setNote] = useState('');
	const [busy, setBusy] = useState(false);
	const [err, setErr] = useState<string | null>(null);

	const take = (x: MyPromptView | OrgPromptView) => {
		if (mode === 'me') setMe(x as MyPromptView);
		else setOrg(x as OrgPromptView);
		setBody(x.effective.body);
		setNote('');
	};

	useEffect(() => {
		(mode === 'me' ? briefApi.myPrompt() : briefApi.orgPrompt())
			.then((x: MyPromptView | OrgPromptView) => {
				if (mode === 'me') setMe(x as MyPromptView);
				else setOrg(x as OrgPromptView);
				setBody(x.effective.body);
			})
			.catch((e: Error) => setErr(plainError(e)));
	}, [mode]);

	const v = mode === 'me' ? me : org;
	const eff: EffectivePrompt | undefined = v?.effective;
	const limits: Limits | undefined = v?.limits;
	const own = mode === 'me' ? (me?.mine ?? []) : (org?.versions ?? []);
	const latestOwn = own[0];
	const current = eff && eff.source === (mode === 'me' ? 'user' : 'org') ? eff.version : null;
	const len = body.trim().length;
	const valid = !!limits && len >= limits.min && len <= limits.max;
	const changed = !!eff && body.trim() !== eff.body.trim();
	const needsNote = mode === 'org' && note.trim().length < 5;

	const act = (p: Promise<MyPromptView | OrgPromptView>, text: string) => {
		setBusy(true);
		setErr(null);
		p.then((x) => {
			take(x);
			onDone?.(text);
		})
			.catch((e: Error) => {
				setErr(plainError(e));
				onError?.(e);
			})
			.finally(() => setBusy(false));
	};

	const save = () =>
		act(
			mode === 'me' ? briefApi.saveMine(body, note) : briefApi.saveOrg(body, note),
			'Morning brief prompt: saved as a new version.',
		);
	const restore = (n: number) =>
		act(
			mode === 'me' ? briefApi.restoreMine(n) : briefApi.restoreOrg(n),
			`Morning brief prompt: version ${n} restored as a new version.`,
		);
	const reset = () =>
		act(
			mode === 'me' ? briefApi.resetMine() : briefApi.resetOrg(),
			mode === 'me'
				? 'Morning brief prompt: you use the organisation default again.'
				: 'Morning brief prompt: the organisation uses the standard prompt again.',
		);

	if (!v)
		return err ? (
			<p className={s.error}>{err}</p>
		) : (
			<p className={s.source}>Loading the prompt…</p>
		);
	const followsAlready = !!latestOwn?.follows_default || !latestOwn;

	return (
		<div className={s.editor}>
			<span className={s.source}>
				{SOURCE[mode][eff!.source]}
				{eff!.version ? ` (version ${eff!.version})` : ''}.
				{mode === 'org' && org
					? ` ${org.followers} ${org.followers === 1 ? 'person uses' : 'people use'} a prompt of their own.`
					: ''}
			</span>
			<label className={s.h3} htmlFor={`brief-prompt-${mode}`}>
				{mode === 'me' ? 'Your prompt' : 'Organisation default'}
			</label>
			<textarea
				id={`brief-prompt-${mode}`}
				className={s.textarea}
				value={body}
				maxLength={limits!.max}
				onChange={(e) => setBody(e.target.value)}
				spellCheck
			/>
			<div className={s.row}>
				<input
					className={s.note}
					value={note}
					maxLength={limits!.note}
					placeholder={
						mode === 'org'
							? 'Reason for this version (required)'
							: 'Note for this version (optional)'
					}
					aria-label={
						mode === 'org' ? 'Reason for this version' : 'Note for this version'
					}
					onChange={(e) => setNote(e.target.value)}
				/>
				<button
					type="button"
					className={s.primary}
					disabled={busy || !valid || !changed || needsNote}
					onClick={save}
				>
					Save as new version
				</button>
				<button
					type="button"
					className={s.secondary}
					disabled={busy || (mode === 'me' ? followsAlready : eff!.source === 'code')}
					onClick={reset}
				>
					{mode === 'me' ? 'Use the organisation default' : 'Use the standard prompt'}
				</button>
				<span className={s.count}>
					{len} / {limits!.max}
					{len > 0 && len < limits!.min ? ` · at least ${limits!.min}` : ''}
				</span>
			</div>
			{err ? <p className={s.error}>{err}</p> : null}
			<h3 className={s.h3}>{mode === 'me' ? 'Your versions' : 'Versions'}</h3>
			<Versions list={own} current={current} busy={busy} onRestore={restore} />
			{mode === 'me' && me && me.org.length ? (
				<>
					<h3 className={s.h3}>Organisation default versions</h3>
					<Versions
						list={me.org}
						current={
							me.org_effective.source === 'org' ? me.org_effective.version : null
						}
						busy={busy}
					/>
				</>
			) : null}
		</div>
	);
}
