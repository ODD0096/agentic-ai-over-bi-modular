<!-- SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
SPDX-License-Identifier: Apache-2.0 -->

# Browser services

These services own browser transport for the remaining legacy screens. Named operations use route builders in config/api.ts. Existing domain helpers retain their request and error contracts while their callers move to named, typed operations. Services that return a Response preserve status and body handling for streams, downloads, and endpoint-specific errors. New JSON integrations use the checked client and follow the existing Admin Feedback or Tags service pattern.
