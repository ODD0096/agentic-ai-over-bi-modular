import { test, expect } from '@playwright/test';

test.describe('Chat home', () => {
	test('clicking the agent opens a small picker, and picking one changes the agent', async ({ page }) => {
		const before = (await (await page.request.get('/api/me/profile')).json()).agent;
		try {
			await page.goto('/chat');
			await page.getByRole('button', { name: /choose another agent/ }).click();
			const pop = page.getByRole('dialog', { name: 'Choose your agent' });
			await expect(pop).toBeVisible();
			await expect(pop.getByRole('button')).toHaveCount(10);
			const pick = before.look?.id === 'mariam' ? 'Rashid' : 'Mariam';
			await pop.getByRole('button', { name: pick }).click();
			await expect(pop).toBeHidden();
			// everyone's chat agent is the Chief of Staff (owner, 13 Nov 2026): picking changes its look, not its name
			await expect(page.locator('.ff-home-center p b')).toHaveText('Chief of Staff');
			await expect.poll(async () => (await (await page.request.get('/api/me/profile')).json()).agent.look?.id).toBe(pick.toLowerCase());
		} finally {
			// put the agent back as it was
			await page.request.put('/api/me/agent', {
				data: { name: before.name, look: before.look, instructions: before.instructions, memory_allowed: before.memory_allowed },
			});
		}
	});

	test('a new conversation opens an empty canvas of its own', async ({ page }) => {
		await page.goto('/chat');
		await page.getByRole('button', { name: /^Canvas$/ }).click();
		const select = page.getByRole('combobox', { name: 'Canvas page' });
		await expect(select.locator('option:checked')).toHaveText(/^Canvas · /, { timeout: 20_000 });
		const id = await select.inputValue();
		await expect(page.locator('.ProseMirror').first()).toBeVisible({ timeout: 20_000 });
		expect((await page.locator('.ProseMirror').first().innerText()).trim()).toBe('');
		await page.request.delete(`/api/canvas/pages/${id}`); // the test's own page
	});
});

test('the agent says each thing once, even while the browser is still loading its voices', async ({ page }) => {
	await page.addInitScript(() => {
		const w = window as unknown as { __spoken: string[] };
		w.__spoken = [];
		const ss = window.speechSynthesis;
		let scheduled = false;
		// voices arrive a moment after the first ask, as they do on a first visit
		ss.getVoices = () => {
			if (!scheduled) {
				scheduled = true;
				setTimeout(() => ss.dispatchEvent(new Event('voiceschanged')), 100);
			}
			return [];
		};
		ss.speak = (u: SpeechSynthesisUtterance) => {
			w.__spoken.push(u.text);
			setTimeout(() => {
				u.onstart?.(new Event('start') as SpeechSynthesisEvent);
				setTimeout(() => u.onend?.(new Event('end') as SpeechSynthesisEvent), 30);
			}, 10);
		};
		ss.cancel = () => undefined;
	});
	await page.goto('/chat');
	await page.getByRole('button', { name: 'Talk with your agent' }).click();
	await expect(page.getByRole('dialog', { name: /Voice conversation with/ })).toBeVisible();
	await page.waitForTimeout(2000);
	const spoken = await page.evaluate(() => (window as unknown as { __spoken: string[] }).__spoken);
	const greeting = spoken.filter((t) => /portfolio/i.test(t));
	expect(greeting.length, spoken.join(' | ')).toBe(1);
});
