// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { FC, SVGProps } from 'react';
import { iconRegistry, type RegisteredIconName } from './registry';

export type IconProps = SVGProps<SVGSVGElement> & {
	name: RegisteredIconName;
	size?: number | string;
	label?: string;
};

export const Icon: FC<IconProps> = ({
	name,
	size,
	label,
	className,
	width,
	height,
	style,
	...props
}) => {
	const SvgComponent = iconRegistry[name];
	if (!SvgComponent) {
		return null;
	}

	const resolvedWidth = size ?? width;
	const resolvedHeight = size ?? height;

	if (typeof SvgComponent === 'string') {
		return (
			<span
				role={label ? 'img' : undefined}
				aria-hidden={label ? undefined : 'true'}
				aria-label={label}
				className={className}
				style={{
					display: 'inline-block',
					width: resolvedWidth,
					height: resolvedHeight,
					...style,
				}}
				data-icon={name}
			/>
		);
	}

	return (
		<SvgComponent
			width={resolvedWidth}
			height={resolvedHeight}
			className={className}
			style={style}
			aria-hidden={label ? undefined : 'true'}
			aria-label={label}
			role={label ? 'img' : undefined}
			focusable="false"
			{...props}
		/>
	);
};

export { iconRegistry, type RegisteredIconName };
