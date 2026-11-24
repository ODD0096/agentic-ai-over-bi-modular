// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/** What a route shows the moment it is clicked, while its server part renders: the shape of a page (a heading, a
 *  row of tiles, two cards), no figures. Without it a click looks like nothing happened until the page is ready. */
export function RouteSkeleton() {
	const block = 'animate-pulse rounded-xl bg-zinc-200/70 dark:bg-zinc-800/70';
	return (
		<div className="flex w-full flex-col gap-4 p-6" aria-busy="true" aria-label="Loading">
			<div className={`${block} h-7 w-64 max-w-full`} />
			<div className="grid grid-cols-2 gap-3 md:grid-cols-4">
				{[0, 1, 2, 3].map((i) => (
					<div key={i} className={`${block} h-24`} />
				))}
			</div>
			<div className="grid grid-cols-1 gap-3 md:grid-cols-2">
				<div className={`${block} h-64`} />
				<div className={`${block} h-64`} />
			</div>
		</div>
	);
}
