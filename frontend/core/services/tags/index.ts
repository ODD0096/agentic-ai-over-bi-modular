// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

export { createTagService, tagService, type TagService, type TagsListParams } from './tags.service';
export {
	addTagToVocabulary,
	invalidateTagVocabulary,
	tagQueries,
	useCreateTag,
	useDeleteTag,
	useUpdateTag,
} from './tags.queries';
