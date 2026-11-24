// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/** Application roles. Mirrors the `role` column Better Auth's admin plugin manages. */
export enum Role {
	Admin = 'admin',
	Viewer = 'viewer',
}

export const isRole = (value: unknown): value is Role =>
	value === Role.Admin || value === Role.Viewer;
