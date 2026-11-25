// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';
import { useState } from 'react';
import { useTranslations } from 'next-intl';
import type { FeedbackItem } from '@core/services/adminFeedback/adminFeedback.service';
import { plainError } from '@lib/failText';
import { useSaveFeedbackTriage } from '@features/admin-feedback/hooks/useAdminFeedback';
import styles from '@components/admin/admin.module.css';

const TRIAGE = ['new', 'wrong', 'hallucination', 'dismissed', 'fixed'] as const;

/** An administrator triages an answer: wrong or a hallucination (with what was wrong), dismissed or fixed. */
export const FeedbackTriage = ({ userId, item }: { userId: string; item: FeedbackItem }) => {
	const t = useTranslations('adminFeedback');
	const mutation = useSaveFeedbackTriage(userId, item.message_id);
	const [status, setStatus] = useState(item.triage?.status ?? 'new');
	const [note, setNote] = useState(item.triage?.note ?? '');
	const changed = status !== (item.triage?.status ?? 'new') || note !== (item.triage?.note ?? '');
	return (
		<div className={styles.row}>
			<select
				className={styles.select}
				aria-label={t('triage')}
				value={status}
				disabled={mutation.isPending}
				onChange={(e) => setStatus(e.target.value)}
			>
				{TRIAGE.map((v) => (
					<option key={v} value={v}>
						{t(v)}
					</option>
				))}
			</select>
			<input
				className={styles.select}
				placeholder={t('notePlaceholder')}
				aria-label={t('note')}
				value={note}
				disabled={mutation.isPending}
				onChange={(e) => setNote(e.target.value)}
			/>
			<button
				type="button"
				className={styles.pill}
				disabled={!changed || mutation.isPending}
				onClick={() => mutation.mutate({ status, note })}
			>
				{t('save')}
			</button>
			{mutation.error && <span className={styles.error}>{plainError(mutation.error)}</span>}
		</div>
	);
};
