import { test, expect } from '@playwright/test';

test('voice mode hears a spoken question even where the browser has no speech service (Whisper on the host)', async ({ page }) => {
	test.setTimeout(120_000);
	// headless Chromium plays no sound, so its spoken greeting would never end; let each sentence end at once
	await page.addInitScript(() => {
		const ss = window.speechSynthesis;
		ss.speak = (u: SpeechSynthesisUtterance) => {
			setTimeout(() => {
				u.onstart?.(new Event('start') as SpeechSynthesisEvent);
				setTimeout(() => u.onend?.(new Event('end') as SpeechSynthesisEvent), 30);
			}, 10);
		};
		ss.cancel = () => undefined;
	});
	await page.goto('/chat');
	await page.getByRole('button', { name: 'Talk with your agent' }).click();
	const dialog = page.getByRole('dialog', { name: /Voice conversation with/ });
	await expect(dialog).toBeVisible();
	// the question from the microphone appears in the transcript as the person's words
	await expect(dialog.getByText(/total ECL by stage/i).first()).toBeVisible({ timeout: 90_000 });
	await page.keyboard.press('Escape');
});
