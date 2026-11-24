// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { FC, SVGProps } from 'react';

import MenuSvg from './svg/menu.svg';
import DotsVerticalSvg from './svg/dots-vertical.svg';
import PencilSvg from './svg/pencil.svg';
import TrashSvg from './svg/trash.svg';
import SendSvg from './svg/send.svg';
import StopSvg from './svg/stop.svg';
import CheckSvg from './svg/check.svg';
import CopySvg from './svg/copy.svg';
import ChatBubbleSvg from './svg/chat-bubble.svg';
import ChevronRightSvg from './svg/chevron-right.svg';
export { ChevronRightSvg };
import NvidiaLogoSvg from './svg/nvidia-logo.svg';
import DatabaseSvg from './svg/database.svg';
import SettingsSvg from './svg/settings.svg';
import ChartBarSvg from './svg/chart-bar.svg';
import ChartLineSvg from './svg/chart-line.svg';
import TableSvg from './svg/table.svg';
import ViewSvg from './svg/view.svg';
import MaterializedViewSvg from './svg/materialized-view.svg';
import SchemaSvg from './svg/schema.svg';
import ColumnSvg from './svg/column.svg';
import UsersSvg from './svg/users.svg';
import UserSvg from './svg/user.svg';
import KeySvg from './svg/key.svg';
import TagSvg from './svg/tag.svg';
import TermsSvg from './svg/terms.svg';
import ExplorationSvg from './svg/exploration.svg';
import LinkSvg from './svg/link.svg';
import ExternalLinkSvg from './svg/external-link.svg';
import ConnectionSvg from './svg/connection.svg';
import CertificationSvg from './svg/certification.svg';
import CloseSvg from './svg/close.svg';
import PlusSvg from './svg/plus.svg';
import DownloadSvg from './svg/download.svg';
import UploadSvg from './svg/upload.svg';
import CodeBracketSvg from './svg/code-bracket.svg';
import LightningSvg from './svg/lightning.svg';
import DiscoverySvg from './svg/discovery.svg';
import FilterSvg from './svg/filter.svg';
import SnowflakeSvg from './svg/snowflake.svg';

export const ChevronDownSvg: FC<SVGProps<SVGSVGElement>> = (props) => (
	<svg
		viewBox="0 0 24 24"
		fill="none"
		stroke="currentColor"
		strokeWidth="2"
		strokeLinecap="round"
		strokeLinejoin="round"
		{...props}
	>
		<path d="m6 9 6 6 6-6" />
	</svg>
);

export const ChevronUpSvg: FC<SVGProps<SVGSVGElement>> = (props) => (
	<svg
		viewBox="0 0 24 24"
		fill="none"
		stroke="currentColor"
		strokeWidth="2"
		strokeLinecap="round"
		strokeLinejoin="round"
		{...props}
	>
		<path d="m18 15-6-6-6 6" />
	</svg>
);

export const ChevronLeftSvg: FC<SVGProps<SVGSVGElement>> = (props) => (
	<svg
		viewBox="0 0 24 24"
		fill="none"
		stroke="currentColor"
		strokeWidth="2"
		strokeLinecap="round"
		strokeLinejoin="round"
		{...props}
	>
		<path d="m15 18-6-6 6-6" />
	</svg>
);

export const iconRegistry: Record<string, FC<SVGProps<SVGSVGElement>>> = {
	close: CloseSvg,
	plus: PlusSvg,
	menu: MenuSvg,
	'dots-vertical': DotsVerticalSvg,
	pencil: PencilSvg,
	trash: TrashSvg,
	send: SendSvg,
	stop: StopSvg,
	check: CheckSvg,
	copy: CopySvg,
	'chat-bubble': ChatBubbleSvg,
	'chevron-right': ChevronRightSvg,
	'chevron-left': ChevronLeftSvg,
	'chevron-down': ChevronDownSvg,
	'chevron-up': ChevronUpSvg,
	'nvidia-logo': NvidiaLogoSvg,
	database: DatabaseSvg,
	settings: SettingsSvg,
	'chart-bar': ChartBarSvg,
	'chart-line': ChartLineSvg,
	table: TableSvg,
	view: ViewSvg,
	'materialized-view': MaterializedViewSvg,
	schema: SchemaSvg,
	column: ColumnSvg,
	users: UsersSvg,
	user: UserSvg,
	key: KeySvg,
	tag: TagSvg,
	terms: TermsSvg,
	exploration: ExplorationSvg,
	link: LinkSvg,
	'external-link': ExternalLinkSvg,
	connection: ConnectionSvg,
	certification: CertificationSvg,
	download: DownloadSvg,
	upload: UploadSvg,
	'code-bracket': CodeBracketSvg,
	lightning: LightningSvg,
	discovery: DiscoverySvg,
	filter: FilterSvg,
	snowflake: SnowflakeSvg,
};

export type RegisteredIconName = keyof typeof iconRegistry | (string & {});
