'use client';

/* The reader's personalisation (the one agent, its settings and skills, the display currency),
   read once per page and shared by every component that shows the agent, formats money or picks
   the chat renderer. Saving it calls `refreshPersonal()`. */

import { useEffect, useState } from 'react';
import type { AgentLook } from '@components/personal/agents';
import type { Money } from '@lib/money';
import { profileBrowserService } from '@core/services/browser/profile';


export type Agent = { name: string; look: AgentLook | null; instructions: string; memory_allowed: boolean };
export type Skill = {
	id: string;
	builtin_key: string | null;
	name: string;
	description: string;
	body: string;
	applies_to: ('chat' | 'insights' | 'report' | 'canvas')[];
	enabled: boolean;
	source: 'built-in' | 'edited' | 'uploaded' | 'own';
	default_body: string | null;
};
export type Settings = {
	tone: 'business' | 'friendly' | 'formal' | 'direct';
	length: 'short' | 'normal' | 'extended';
	detail: 'executive' | 'professional' | 'expert';
	stance: 'descriptive' | 'advisory';
	prefer_tables: boolean;
	summary_top: 'always' | 'optional' | 'never';
	chart: 'auto' | 'bar' | 'line' | 'area' | 'pie' | 'table';
	period: '7d' | '30d' | '90d' | 'ytd';
	currency: string;
	risk_policy: 'organisation' | 'personal';
	research: 'quick' | 'standard' | 'extended';
	web_search: 'allowed' | 'limited';
	tool_sql: boolean;
	tool_plugins: boolean;
	tool_email: boolean;
	tool_reports: boolean;
	tool_canvas: boolean;
	/** voice mode: the agent's dialect and voice; 'auto' follows its figure */
	dialect: 'auto' | 'msa' | 'ae' | 'sa' | 'qa' | 'kw' | 'eg' | 'levant' | 'ma';
	voice_gender: 'auto' | 'male' | 'female';
	/** the PowerPoint report: made by an AI agent with SlidePoise, or the quick template */
	slide_maker: 'slidepoise' | 'template';
	slide_agent: 'codex' | 'claude';
	slide_images: 'agent' | 'openai' | 'gemini';
};
export type Thresholds = { stage3_critical: number; stage3_high: number; stage3_medium: number; growth_weak: number; growth_watch: number };
export type Personal = {
	about: string;
	renderer: 'openui' | 'oiu';
	learn_mode: 'off' | 'suggest' | 'auto';
	sensitive_confirm: boolean;
	is_admin: boolean;
	agent: Agent;
	settings: Settings;
	settings_spec: Record<keyof Settings, { options: (string | boolean)[]; priority: 'P0' | 'P1'; default: string | boolean }>;
	skills: Skill[];
	money: Money;
	rates: Record<string, { rate: number; source: string; as_of: string | null; set_by: string }>;
	thresholds: Thresholds & { source: string };
	org_thresholds: Thresholds;
	dashboard_period: 'mom' | '3m' | 'qtd' | 'ytd';
	/** what the agent may do when it carries out a task (Tasks) */
	tools: Record<'sql' | 'web' | 'plugins' | 'email' | 'reports' | 'canvas', boolean>;
	tool_labels: Record<string, string>;
};

let cache: Promise<Personal | null> | null = null;
const listeners = new Set<(p: Personal | null) => void>();

function load(): Promise<Personal | null> {
	cache ??= profileBrowserService.get()
		.then((r) => (r.ok ? (r.json() as Promise<Personal>) : null))
		.catch(() => null)
		.then((p) => {
			if (!p) cache = null; // a failed read is not kept: the next caller asks again
			return p;
		});
	return cache;
}

/** Read again after a change, and tell every component that shows it. */
export function refreshPersonal(): Promise<Personal | null> {
	cache = null;
	return load().then((p) => {
		listeners.forEach((fn) => fn(p));
		if (p && typeof document !== 'undefined') {
			// the server layout reads this to hide amounts until they are shown in the chosen currency
			document.cookie = `ecl_ccy=${p.money.currency}; path=/; max-age=31536000; samesite=lax`;
		}
		return p;
	});
}

export function usePersonal(): Personal | null {
	const [p, setP] = useState<Personal | null>(null);
	useEffect(() => {
		let live = true;
		let timer: ReturnType<typeof setTimeout> | undefined;
		// a read that fails (the API restarting, say) is tried again a few times
		const read = (attempt: number) =>
			load().then((v) => {
				if (!live) return;
				if (v) setP(v);
				else if (attempt < 4) timer = setTimeout(() => read(attempt + 1), 1500 * (attempt + 1));
			});
		read(0);
		listeners.add(setP);
		return () => {
			live = false;
			clearTimeout(timer);
			listeners.delete(setP);
		};
	}, []);
	return p;
}

/** Read the profile outside React (the currency layer). */
export const loadPersonal = load;
