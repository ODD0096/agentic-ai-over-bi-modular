// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { queryKeys } from '@core/query/keys';
import { sqlQueryTimeoutService, visualizationService } from '@core/services/settings';

export type AgentSettingsValues = { visualization: boolean; timeoutSeconds: number };

export const useAgentSettings = (initialSettings: AgentSettingsValues) => {
	const queryClient = useQueryClient();
	const queryKey = queryKeys.agentSettings.all;
	const { data: values } = useQuery({
		queryKey,
		initialData: initialSettings,
		staleTime: 60_000,
		queryFn: async () => {
			const [visualization, timeout] = await Promise.all([
				visualizationService.get(),
				sqlQueryTimeoutService.get(),
			]);
			return { visualization: visualization.enabled, timeoutSeconds: timeout.seconds };
		},
	});
	const saveVisualization = useMutation({
		mutationFn: (enabled: boolean) => visualizationService.setEnabled(enabled),
		onMutate: () => queryClient.cancelQueries({ queryKey }),
		onSuccess: ({ enabled }) => {
			queryClient.setQueryData<AgentSettingsValues>(queryKey, (current) => ({
				...(current ?? initialSettings),
				visualization: enabled,
			}));
		},
	});
	const saveTimeout = useMutation({
		mutationFn: (seconds: number) => sqlQueryTimeoutService.set(seconds),
		onMutate: () => queryClient.cancelQueries({ queryKey }),
		onSuccess: ({ seconds }) => {
			queryClient.setQueryData<AgentSettingsValues>(queryKey, (current) => ({
				...(current ?? initialSettings),
				timeoutSeconds: seconds,
			}));
		},
	});
	return { values, saveVisualization, saveTimeout };
};
