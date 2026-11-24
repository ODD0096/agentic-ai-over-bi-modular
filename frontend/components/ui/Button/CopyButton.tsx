// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useState } from 'react';
import { Button, type ButtonProps } from './Button';
import { Icon } from '@/components/icons';

export type CopyButtonProps = Omit<ButtonProps, 'onClick'> & {
	text: string;
	onCopy?: () => void;
	copiedTimeout?: number;
};

export const CopyButton = ({
	text,
	onCopy,
	copiedTimeout = 2000,
	children,
	...props
}: CopyButtonProps) => {
	const [copied, setCopied] = useState(false);

	const handleCopy = async () => {
		try {
			await navigator.clipboard.writeText(text);
			setCopied(true);
			onCopy?.();
			setTimeout(() => setCopied(false), copiedTimeout);
		} catch {
			/* clipboard error */
		}
	};

	return (
		<Button onClick={handleCopy} {...props}>
			{copied ? (
				<Icon name="check" size={14} className="text-emerald-500" />
			) : (
				<Icon name="copy" size={14} />
			)}
			{children}
		</Button>
	);
};
