// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useTranslations } from 'next-intl';
import { ConfirmModal } from '@components/ui/Dialog';
import type { Tag } from '@/types/tags';

type DeleteTagDialogProps = {
	/** The tag to delete; the dialog is open while there is one. */
	tag: Tag | null;
	deleting: boolean;
	error: string | null;
	onConfirm: () => void;
	onCancel: () => void;
};

export const DeleteTagDialog = ({
	tag,
	deleting,
	error,
	onConfirm,
	onCancel,
}: DeleteTagDialogProps) => {
	const t = useTranslations('tags.delete');

	return (
		<ConfirmModal
			open={tag !== null}
			title={t('title')}
			message={tag == null ? '' : t('confirm', { name: tag.name })}
			onConfirm={onConfirm}
			onCancel={onCancel}
			confirming={deleting}
			error={error}
		/>
	);
};
