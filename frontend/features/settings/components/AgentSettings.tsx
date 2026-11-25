// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useState } from 'react';
import { useFormatter, useTranslations } from 'next-intl';
import {
	useAgentSettings,
	type AgentSettingsValues,
} from '@features/settings/hooks/useAgentSettings';
import { plainError } from '@lib/failText';
import { Button } from '@components/ui/Button';
import { Toast, ToastVariant } from '@components/ui/Toast';
import { ButtonTheme, Size } from '@/enums/button';
import {
	DEFAULT_SQL_QUERY_TIMEOUT_SECONDS,
	MAX_SQL_QUERY_TIMEOUT_SECONDS,
	MIN_SQL_QUERY_TIMEOUT_SECONDS,
	isValidSqlQueryTimeout,
} from '@lib/sqlQueryTimeout';

export const AgentSettings = ({
	initialSettings,
	canEdit,
}: {
	initialSettings: AgentSettingsValues;
	canEdit: boolean;
}) => {
	const t = useTranslations('agentSettings');
	const common = useTranslations('common');
	const format = useFormatter();
	const { values, saveVisualization, saveTimeout } = useAgentSettings(initialSettings);
	const [draft, setTimeoutDraft] = useState<string | null>(null);
	const [error, setError] = useState<string | null>(null);
	const timeoutDraft = draft ?? String(values.timeoutSeconds);
	const draftSeconds = Number(timeoutDraft);
	const draftValid = timeoutDraft.trim() !== '' && isValidSqlQueryTimeout(draftSeconds);
	const timeoutDirty = draftValid && draftSeconds !== values.timeoutSeconds;
	const saving = saveVisualization.isPending;
	const savingTimeout = saveTimeout.isPending;
	const visualization = saving
		? (saveVisualization.variables ?? values.visualization)
		: values.visualization;

	const reportError = (failure: Error) => setError(plainError(failure) || t('saveError'));

	const handleToggle = () => {
		if (!canEdit || saving) return;
		setError(null);
		saveVisualization.mutate(!values.visualization, { onError: reportError });
	};

	const handleSaveTimeout = () => {
		if (!canEdit || savingTimeout || !timeoutDirty) return;
		setError(null);
		saveTimeout.mutate(draftSeconds, {
			onSuccess: () => setTimeoutDraft(null),
			onError: reportError,
		});
	};

	return (
		<main className="min-h-0 min-w-0 flex-1 overflow-y-auto bg-[linear-gradient(180deg,rgba(255,255,255,1)_0%,rgba(250,250,250,0.6)_100%)] px-7 py-6 sm:px-10 sm:py-7 dark:bg-[linear-gradient(180deg,rgba(9,9,11,1)_0%,rgba(24,24,27,0.5)_100%)]">
			<div className="w-full space-y-5">
				<h1 className="text-base font-semibold text-heading dark:text-zinc-100">
					{t('heading')}
				</h1>

				<div className="rounded-lg border border-zinc-200/90 bg-white/90 p-4 shadow-sm ring-1 ring-zinc-950/[0.04] dark:border-zinc-700/90 dark:bg-zinc-950/50 dark:ring-white/[0.06]">
					<div className="flex items-center justify-between gap-4">
						<div className="min-w-0">
							<h2 className="text-sm font-semibold text-heading dark:text-zinc-100">
								{t('visualizationLabel')}
							</h2>
							<p className="mt-1 text-xs text-secondary dark:text-zinc-400">
								{t('visualizationDescription')}
							</p>
						</div>
						<button
							type="button"
							role="switch"
							aria-checked={visualization}
							aria-label={t('visualizationLabel')}
							disabled={!canEdit || saving}
							onClick={handleToggle}
							className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
								visualization
									? 'bg-[var(--ff-accent)]'
									: 'bg-zinc-300 dark:bg-zinc-600'
							}`}
						>
							<span
								className={`inline-block h-5 w-5 transform rounded-full bg-white shadow transition-transform ${
									visualization ? 'translate-x-5' : 'translate-x-0.5'
								}`}
							/>
						</button>
					</div>
				</div>

				<div className="rounded-lg border border-zinc-200/90 bg-white/90 p-4 shadow-sm ring-1 ring-zinc-950/[0.04] dark:border-zinc-700/90 dark:bg-zinc-950/50 dark:ring-white/[0.06]">
					<form
						className="flex items-center justify-between gap-4"
						onSubmit={(e) => {
							e.preventDefault();
							handleSaveTimeout();
						}}
					>
						<div className="min-w-0">
							<label
								htmlFor="sql-query-timeout"
								className="text-sm font-semibold text-heading dark:text-zinc-100"
							>
								{t('timeoutLabel')}
							</label>
							<p className="mt-1 text-xs text-secondary dark:text-zinc-400">
								{t('timeoutDescription', {
									min: format.number(MIN_SQL_QUERY_TIMEOUT_SECONDS),
									max: format.number(MAX_SQL_QUERY_TIMEOUT_SECONDS),
									defaultValue: format.number(DEFAULT_SQL_QUERY_TIMEOUT_SECONDS),
								})}
							</p>
						</div>
						<div className="flex shrink-0 items-center gap-2">
							<input
								id="sql-query-timeout"
								type="number"
								inputMode="numeric"
								min={MIN_SQL_QUERY_TIMEOUT_SECONDS}
								max={MAX_SQL_QUERY_TIMEOUT_SECONDS}
								step={1}
								value={timeoutDraft}
								disabled={!canEdit || savingTimeout}
								aria-invalid={!draftValid}
								onChange={(e) => setTimeoutDraft(e.target.value)}
								className="h-9 w-24 rounded-md border border-zinc-300 bg-white px-3 text-sm text-body outline-none transition-colors focus:border-[var(--ff-accent)] focus:ring-2 focus:ring-[var(--ff-accent)]/30 disabled:cursor-not-allowed disabled:bg-zinc-100 disabled:text-disabled aria-[invalid=true]:border-red-500 dark:border-zinc-600 dark:bg-zinc-900 dark:text-zinc-300 dark:disabled:bg-zinc-800/50 dark:disabled:text-zinc-400"
							/>
							<Button
								theme={ButtonTheme.Primary}
								size={Size.REGULAR}
								type="submit"
								disabled={!canEdit || savingTimeout || !timeoutDirty}
							>
								{savingTimeout ? t('saving') : common('actions.save')}
							</Button>
						</div>
					</form>
				</div>
			</div>

			<Toast
				open={error !== null}
				message={error ?? ''}
				variant={ToastVariant.Error}
				onClose={() => setError(null)}
			/>
		</main>
	);
};
