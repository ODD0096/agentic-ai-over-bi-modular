// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';
import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useFormatter, useTranslations } from 'next-intl';
import { PageHeader } from '@components/work/ui';
import type { FeedbackFilter } from '@core/services/adminFeedback/adminFeedback.service';
import { plainError } from '@lib/failText';
import { feedbackQuery } from '@features/admin-feedback/hooks/useAdminFeedback';
import styles from '@components/admin/admin.module.css';
import { FeedbackTriage } from './FeedbackTriage';

export const AdminFeedback = ({ userId }: { userId: string }) => {
	const [filter, setFilter] = useState<FeedbackFilter>('');
	const t = useTranslations('adminFeedback');
	const format = useFormatter();
	const { data: items, error } = useQuery(feedbackQuery(userId, filter));

	return (
		<div className={styles.page}>
			<PageHeader
				title={t('title')}
				sub={t('description')}
				actions={
					<div className={styles.row} role="radiogroup" aria-label={t('show')}>
						{(
							[
								['', 'all'],
								['up', 'helpful'],
								['down', 'notHelpful'],
							] as const
						).map(([v, label]) => (
							<button
								key={v}
								type="button"
								role="radio"
								aria-checked={filter === v}
								className={filter === v ? styles.pillOn : styles.pill}
								onClick={() => setFilter(v)}
							>
								{t(label)}
							</button>
						))}
					</div>
				}
			/>
			{error && <p className={styles.error}>{plainError(error)}</p>}
			{!items && !error && <div className={styles.skeleton} />}
			{items && items.length === 0 && <p className={styles.muted}>{t('empty')}</p>}
			{items && items.length > 0 && (
				<ul className={styles.feed}>
					{items.map((i) => (
						<li key={i.message_id} className={styles.feedItem}>
							<div className={styles.row} style={{ justifyContent: 'space-between' }}>
								<span>
									<b>{i.who}</b>{' '}
									{i.thumb === 'up' && (
										<span className={styles.up}>{t('helpfulMarker')}</span>
									)}
									{i.thumb === 'down' && (
										<span className={styles.down}>{t('notHelpfulMarker')}</span>
									)}
								</span>
								<span className={styles.muted}>
									{format.dateTime(new Date(i.updated_at), {
										day: 'numeric',
										month: 'short',
										hour: '2-digit',
										minute: '2-digit',
									})}
								</span>
							</div>
							{i.question && (
								<span>
									{t('question')} <q>{i.question}</q>
								</span>
							)}
							{i.comment && <span>{t('quotedComment', { comment: i.comment })}</span>}
							{i.scores && Object.keys(i.scores).length > 0 && (
								<div className={styles.row}>
									{Object.entries(i.scores).map(([k, v]) => (
										<span key={k} className={styles.tag}>
											{t('score', {
												name: k.replace(/_/g, ' '),
												value: format.number(v),
											})}
										</span>
									))}
								</div>
							)}
							{i.answer && <p className={styles.answer}>{i.answer}</p>}
							<FeedbackTriage userId={userId} item={i} />
						</li>
					))}
				</ul>
			)}
		</div>
	);
};
