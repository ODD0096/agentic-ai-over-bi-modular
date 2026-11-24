// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

/** Join class names and resolve conflicting Tailwind utilities, last one wins (the shadcn/ui helper). */
export const cn = (...inputs: ClassValue[]) => twMerge(clsx(inputs));
