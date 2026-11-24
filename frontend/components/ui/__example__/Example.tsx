// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { useState } from 'react';

export const Example = ({ label }: { label: string }) => {
	const [count, setCount] = useState(0);
	return (
		<button type="button" onClick={() => setCount((c) => c + 1)}>
			{label}: {count}
		</button>
	);
};
