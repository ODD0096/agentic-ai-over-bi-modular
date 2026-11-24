// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { useState } from 'react';
import { useCreateTag, useDeleteTag, useUpdateTag } from '@core/services/tags';
import { plainError } from '@lib/failText';
import type { Tag } from '@/types/tags';

/**
 * The open name dialog, and which tag it renames. One dialog serves both actions: the field, its length cap and the duplicate-name
 * check are the same for a new name and a changed one, and the only difference is which request the submit button makes.
 */
export type NameDialog = { mode: 'create' } | { mode: 'rename'; tag: Tag };

/**
 * Creating, renaming and deleting a tag, and the two dialogs that ask for it.
 *
 * `onChanged` is called after a write has landed. The caller re-reads the list rather than patching the rows on screen: the list is
 * ordered by name and read a page at a time, so a new, renamed or deleted tag generally belongs in a window nobody has loaded, and a
 * create or a delete moves every later tag one place along, which is what the loaded pages were windows on.
 *
 * The mutations tell the shared vocabulary after each write: every tag picker in the app reads it, and that is what keeps a tag
 * renamed here from lingering under its old name in a picker opened later in the same session.
 */
export const useTagActions = ({ onChanged }: { onChanged: () => void }) => {
	const createTag = useCreateTag();
	const updateTag = useUpdateTag();
	const deleteTag = useDeleteTag();

	const [dialog, setDialog] = useState<NameDialog | null>(null);
	const [name, setNameState] = useState('');
	const [submitting, setSubmitting] = useState(false);
	const [submitError, setSubmitError] = useState<string | null>(null);

	const [tagToDelete, setTagToDelete] = useState<Tag | null>(null);
	const [deleting, setDeleting] = useState(false);
	const [deleteError, setDeleteError] = useState<string | null>(null);

	const trimmedName = name.trim();
	const renaming = dialog?.mode === 'rename' ? dialog.tag : null;
	// A rename has to change something: submitting the identical name would advance `modified` and leave the row reading as edited when
	// it was not. A name another tag holds is *not* checked here: with a page of the vocabulary on screen the check would read a
	// fraction of it and stay quiet about a duplicate on a page nobody has scrolled to, which is worse than not claiming to check at
	// all. The database's unique index owns the rule; the 409 it answers becomes `submitError`, in the backend's own wording.
	const unchanged = renaming != null && trimmedName === renaming.name;
	const canSubmit = !submitting && trimmedName.length > 0 && !unchanged;

	const setName = (value: string) => {
		setNameState(value);
		// The message names the name that was refused ("a tag with this name already exists"), so editing the name makes it stale.
		setSubmitError(null);
	};

	const openCreate = () => {
		setNameState('');
		setSubmitError(null);
		setDialog({ mode: 'create' });
	};

	// Opens on the tag's current name rather than empty: a rename is usually an edit of what is there, and it is what `unchanged`
	// measures against.
	const openRename = (tag: Tag) => {
		setNameState(tag.name);
		setSubmitError(null);
		setDialog({ mode: 'rename', tag });
	};

	const closeDialog = () => {
		if (submitting) return;
		setDialog(null);
		setSubmitError(null);
	};

	const submit = async () => {
		if (!canSubmit || dialog == null) return;
		setSubmitting(true);
		setSubmitError(null);
		try {
			if (dialog.mode === 'create') await createTag.mutateAsync({ name: trimmedName });
			else
				await updateTag.mutateAsync({ tagId: dialog.tag.id, input: { name: trimmedName } });
		} catch (failure) {
			setSubmitting(false);
			setSubmitError(plainError(failure));
			return;
		}
		setSubmitting(false);
		setDialog(null);
		onChanged();
	};

	const requestDelete = (tag: Tag) => {
		setDeleteError(null);
		setTagToDelete(tag);
	};

	const cancelDelete = () => {
		if (deleting) return;
		setTagToDelete(null);
		setDeleteError(null);
	};

	const confirmDelete = async () => {
		if (tagToDelete == null) return;
		setDeleting(true);
		setDeleteError(null);
		try {
			await deleteTag.mutateAsync(tagToDelete.id);
		} catch (failure) {
			setDeleting(false);
			setDeleteError(plainError(failure));
			return;
		}
		setDeleting(false);
		setTagToDelete(null);
		onChanged();
	};

	return {
		dialog: {
			open: dialog !== null,
			renaming,
			name,
			setName,
			submitting,
			submitError,
			canSubmit,
			openCreate,
			openRename,
			close: closeDialog,
			submit,
		},
		remove: {
			tag: tagToDelete,
			deleting,
			error: deleteError,
			request: requestDelete,
			cancel: cancelDelete,
			confirm: confirmDelete,
		},
	};
};
