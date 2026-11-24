// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { FC } from 'react';
import { Icon as BaseIcon, type IconProps as BaseIconProps } from '@/components/icons';

export enum IconName {
	Close = 'close',
	Plus = 'plus',
	Menu = 'menu',
	DotsVertical = 'dots-vertical',
	Pencil = 'pencil',
	Trash = 'trash',
	Send = 'send',
	Stop = 'stop',
	Check = 'check',
	Copy = 'copy',
	ChatBubble = 'chat-bubble',
	ChevronRight = 'chevron-right',
	NvidiaLogo = 'nvidia-logo',
	Database = 'database',
	Settings = 'settings',
	ChartBar = 'chart-bar',
	ChartLine = 'chart-line',
	Table = 'table',
	View = 'view',
	MaterializedView = 'materialized-view',
	Schema = 'schema',
	Column = 'column',
	Users = 'users',
	User = 'user',
	Key = 'key',
	Tag = 'tag',
	Terms = 'terms',
	Exploration = 'exploration',
	Link = 'link',
	ExternalLink = 'external-link',
	Connection = 'connection',
	Certification = 'certification',
	Download = 'download',
	Upload = 'upload',
	CodeBracket = 'code-bracket',
	Lightning = 'lightning',
	Discovery = 'discovery',
	Filter = 'filter',
}

export type IconProps = BaseIconProps;

export const Icon: FC<IconProps> = (props) => <BaseIcon {...props} />;
