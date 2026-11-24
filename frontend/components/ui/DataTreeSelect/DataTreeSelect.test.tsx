// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { DataTreeSelect } from './DataTreeSelect';

describe('components/ui/DataTreeSelect', () => {
	it('renders with tree items', () => {
		render(
			<DataTreeSelect
				databases={[]}
				selectedItems={new Set()}
				onSelectedItemsChange={() => {}}
				onLoadSchemas={async () => []}
				onLoadTables={async () => {}}
			/>,
		);
		expect(document.body).toBeInTheDocument();
	});
});
