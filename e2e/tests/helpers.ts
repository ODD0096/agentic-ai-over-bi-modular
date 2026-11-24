import { readFileSync } from 'node:fs';
import { expect, type Page } from '@playwright/test';

/** An account from the project's .env by its prefix (<PREFIX>_EMAIL, <PREFIX>_PASSWORD), e.g. AZIRRA_DEMO_ADMIN. */
export function envCredentials(prefix: string): { email: string; password: string } {
	const env = Object.fromEntries(
		readFileSync(new URL('../../.env', import.meta.url), 'utf8')
			.split('\n')
			.filter((l) => l.includes('=') && !l.trim().startsWith('#'))
			.map((l) => [l.slice(0, l.indexOf('=')).trim(), l.slice(l.indexOf('=') + 1).trim().replace(/^['"]|['"]$/g, '')]),
	);
	return { email: env[`${prefix}_EMAIL`], password: env[`${prefix}_PASSWORD`] };
}

/** The test administrator from the project's .env (the app's own seed account). */
export function adminCredentials(): { email: string; password: string } {
	const env = Object.fromEntries(
		readFileSync(new URL('../../.env', import.meta.url), 'utf8')
			.split('\n')
			.filter((l) => l.includes('=') && !l.trim().startsWith('#'))
			.map((l) => [l.slice(0, l.indexOf('=')).trim(), l.slice(l.indexOf('=') + 1).trim().replace(/^['"]|['"]$/g, '')]),
	);
	return { email: env.AUTO_ONTOLOGY_ADMIN_EMAIL, password: env.AUTO_ONTOLOGY_ADMIN_PASSWORD };
}

/** Console errors a page raised (ignoring aborted fetches during navigation). */
export function watchErrors(page: Page): string[] {
	const errors: string[] = [];
	page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
	page.on('console', (m) => {
		// a failed request is reported with its URL below; the browser's own line names no URL
		if (m.type() === 'error' && !/ERR_ABORTED|Failed to load resource/.test(m.text())) errors.push(m.text());
	});
	page.on('response', (r) => {
		if (r.status() >= 400 && r.url().includes('/api/')) errors.push(`${r.status()} ${r.request().method()} ${new URL(r.url()).pathname}`);
	});
	return errors;
}

export async function setLanguage(page: Page, lang: 'en' | 'ar') {
	await page.context().addCookies([{ name: 'ecl_lang', value: lang, url: page.url().startsWith('http') ? page.url() : 'http://localhost:3000' }]);
}

export async function noHorizontalScroll(page: Page) {
	const { sw, cw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }));
	expect(sw, 'page must not scroll sideways').toBeLessThanOrEqual(cw + 1);
}

/** Visible text in English that still contains Latin words (in Arabic mode); terms that stay Latin are allowed. */
export async function latinLeft(page: Page): Promise<string[]> {
	return page.evaluate(() => {
		const keep = /^(SQL|PQL|IFRS ?9?|ECL|EAD|PD|LGD|DPD|EN|ID|URL|API|JSON|CSV|YAML|OpenUI|USD|AED|SAR|EUR|KWD|QAR|BHD|OMR|EGP|MAD|JOD|SGB-\d+|mena_ecl)$/i;
		const out: string[] = [];
		const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
		for (let n = tw.nextNode(); n; n = tw.nextNode()) {
			const t = (n.nodeValue ?? '').trim();
			const p = n.parentElement;
			if (!t || !/[A-Za-z]{3,}/.test(t) || /[؀-ۿ]/.test(t) || keep.test(t)) continue;
			if (!p || p.closest('code,pre,textarea,script,style,option,table,[data-no-translate],[contenteditable]')) continue;
			out.push(t.slice(0, 60));
		}
		return [...new Set(out)];
	});
}
