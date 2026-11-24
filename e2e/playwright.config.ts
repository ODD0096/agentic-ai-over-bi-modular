import { defineConfig } from '@playwright/test';

// The app runs in Docker (docker compose up); these tests drive it as a person would.
export default defineConfig({
	testDir: './tests',
	timeout: 180_000,
	expect: {
		timeout: 20_000,
		// visual baselines (docs/design/references/manifest.yaml): no animation or caret, CSS pixels, a small tolerance
		// for anti-aliasing only
		toHaveScreenshot: { animations: 'disabled', caret: 'hide', scale: 'css', maxDiffPixelRatio: 0.002 },
	},
	// a baseline is written only by an explicit `npm run visual:update`, never as a side effect of a run; it then needs
	// a reviewed entry in the manifest (python -m dev_tools.visual_baselines approve) or the guard test fails
	updateSnapshots: 'none',
	snapshotPathTemplate: '{testDir}/__screenshots__/{testFileName}/{arg}-{platform}{ext}',
	workers: 1,
	retries: 0,
	reporter: [['list'], ['json', { outputFile: 'results/results.json' }], ['html', { outputFolder: 'results/html', open: 'never' }]],
	use: {
		baseURL: process.env.ECL_URL ?? 'http://localhost:3000',
		viewport: { width: 1440, height: 900 },
		screenshot: 'on',
		trace: 'retain-on-failure',
		storageState: 'results/.auth.json',
	},
	projects: [
		{ name: 'setup', testMatch: /auth\.setup\.ts/, use: { storageState: { cookies: [], origins: [] } } },
		{ name: 'app', dependencies: ['setup'], testIgnore: [/auth\.setup\.ts/, /\.mic\.spec\.ts/] },
		// a fake microphone that plays a spoken question: headless Chromium has no speech service of its own, as some
		// browsers do not, so voice mode must read the recording with Whisper on the host
		{
			name: 'mic',
			dependencies: ['setup'],
			testMatch: /\.mic\.spec\.ts/,
			use: {
				permissions: ['microphone'],
				launchOptions: {
					args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', `--use-file-for-fake-audio-capture=${new URL('./fixtures/question.wav', import.meta.url).pathname}`],
				},
			},
		},
	],
	outputDir: 'results/artifacts',
});
