// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useTranslations } from 'next-intl';
import { Icon, IconName } from '@/common/icons';
import { ModalCreateNewItem } from '@/common/modal';
import { MAX_TAG_NAME_LENGTH } from '@/constants/tags';

type TagNameDialogProps = {
	open: boolean;
	/** True when the dialog renames a tag, false when it creates one. */
	renaming: boolean;
	name: string;
	onNameChange: (name: string) => void;
	canSubmit: boolean;
	submitError: string | null;
	onSubmit: () => void;
	onClose: () => void;
};

/** The one dialog that names a new tag or renames an existing one. */
export const TagNameDialog = ({
	open,
	renaming,
	name,
	onNameChange,
	canSubmit,
	submitError,
	onSubmit,
	onClose,
}: TagNameDialogProps) => {
	const t = useTranslations('tags.dialog');

	return (
		<ModalCreateNewItem
			open={open}
			onClose={onClose}
			title={renaming ? t('renameTitle') : t('createTitle')}
			submitLabel={renaming ? t('save') : t('create')}
			canSubmit={canSubmit}
			onSubmit={onSubmit}
			className="w-[520px] max-w-full"
		>
			<div>
				<label
					htmlFor="tag-name"
					className="mb-1.5 flex items-center gap-2 text-sm font-semibold text-heading dark:text-zinc-100"
				>
					<Icon
						name={IconName.Tag}
						className="h-4 w-4 text-secondary dark:text-zinc-400"
					/>
					{t('nameLabel')}
					<span className="font-normal text-secondary dark:text-zinc-500">
						{t('maxHint', { max: MAX_TAG_NAME_LENGTH })}
					</span>
				</label>
				<input
					id="tag-name"
					type="text"
					value={name}
					maxLength={MAX_TAG_NAME_LENGTH}
					onChange={(e) => onNameChange(e.target.value)}
					placeholder={t('namePlaceholder')}
					className={`w-full rounded-lg border bg-white px-3 py-2 text-sm text-body outline-none transition-colors placeholder:text-secondary dark:bg-zinc-900 dark:text-zinc-300 dark:placeholder:text-zinc-500 ${submitError == null ? 'border-zinc-300 focus:border-[var(--ff-accent)] focus:ring-2 focus:ring-[var(--ff-accent)]/30 dark:border-zinc-600' : 'border-red-400 focus:border-red-500 focus:ring-2 focus:ring-red-500/30 dark:border-red-500 dark:focus:border-red-400 dark:focus:ring-red-400/30'}`}
				/>
			</div>

			{submitError ? (
				<div className="rounded-lg border border-red-200/90 bg-red-50 px-3 py-2 text-xs text-red-800 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-200">
					{submitError}
				</div>
			) : null}

			{/* Footer rule. Negative margins cancel the modal body's padding so it spans the full width, as the dialog's header rule does. */}
			<div className="-mx-6 border-t border-zinc-200 dark:border-zinc-700" />
		</ModalCreateNewItem>
	);
};
