// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

/* Admin → Sensitive data (screen audit 20 Nov 2026, H: PII detection was off with nothing saying what that means).
   The off state is stated plainly with its consequence and the recommendation, and one press switches it on. */

import { useState } from 'react';
import { piiDetectionService } from '@core/services/settings';
import { PageHeader } from '@components/work/ui';
import styles from '@components/admin/admin.module.css';

export const PiiSettingsForm = ({ initialEnabled }: { initialEnabled: boolean }) => {
	// Seeded from the server (see page.tsx) so the correct state renders on first paint.
	const [enabled, setEnabled] = useState(initialEnabled);
	const [saving, setSaving] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const [message, setMessage] = useState<string | null>(null);

	const set = async (next: boolean) => {
		if (saving || next === enabled) return;
		setSaving(true);
		setError(null);
		setMessage(null);
		try {
			const result = await piiDetectionService.setEnabled(next);
			setEnabled(result.enabled);
			setMessage(
				result.enabled
					? 'PII detection is on. It applies from the next ingest; run an ingest to classify the existing tables.'
					: 'PII detection is off. Ingest skips PII classification; existing tags stay.',
			);
		} catch {
			setError('The setting could not be saved. Try again.');
		} finally {
			setSaving(false);
		}
	};

	return (
		<div className={styles.page}>
			<PageHeader
				title="Sensitive data"
				sub="Whether ingest looks for personal data (PII) in the catalogue's columns and tags it, so the agents and exports can treat it with care."
			/>
			{error && (
				<p className={styles.error} role="alert">
					{error}
				</p>
			)}
			{message && (
				<p className={styles.muted} role="status">
					{message}
				</p>
			)}
			<section className={styles.panel} aria-labelledby="pii-state">
				<h2 id="pii-state">PII detection: {enabled ? 'On' : 'Off'}</h2>
				{enabled ? (
					<p className={styles.muted}>
						Ingest classifies the catalogue&apos;s columns and attaches the shared PII
						tag to personal data.
					</p>
				) : (
					<>
						<p className={styles.error}>
							Off: ingest does not classify columns, so personal data in new tables is
							not tagged and nothing marks it as sensitive for the agents, the chat or
							exports.
						</p>
						<p className={styles.muted}>
							<b>Recommended: switch it on.</b> It applies from the next ingest; tags
							that exist stay in place either way.
						</p>
					</>
				)}
				<div className={styles.row}>
					{enabled ? (
						<button
							type="button"
							className={styles.pill}
							disabled={saving}
							onClick={() => void set(false)}
						>
							{saving ? 'Saving…' : 'Switch PII detection off'}
						</button>
					) : (
						<button
							type="button"
							className={styles.primaryBtn}
							disabled={saving}
							onClick={() => void set(true)}
						>
							{saving ? 'Switching on…' : 'Switch PII detection on'}
						</button>
					)}
				</div>
			</section>
		</div>
	);
};
