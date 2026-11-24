'use client';

/* Admin → Modules, the product catalogue: the nine business modules and their 52 features (the module map), each
   with the status the server derives from the module folders (modules/_platform/catalogue.py). Read-only: a status
   is never set here. "Partly built" only says that a module folder cites the feature, not that it is complete. */

import styles from './admin.module.css';

export type CatalogueFeature = {
	key: string;
	id: string;
	code: string;
	name: string;
	status: string;
	implemented_by: string[];
};
export type Catalogue = {
	source: string;
	modules: { id: string; name: string; domain: string; features: CatalogueFeature[] }[];
};

const STATUS: Record<string, string> = {
	CATALOGUED: 'Catalogued',
	DESIGNED: 'Designed',
	PARTIAL: 'Partly built',
	VERIFIED_RUNNING: 'Verified running',
	BLOCKED: 'Blocked',
	DEPRECATED: 'Deprecated',
};

export function ProductCatalogue({ c }: { c: Catalogue }) {
	const all = c.modules.flatMap((m) => m.features);
	const built = all.filter((f) => f.implemented_by.length > 0).length;
	return (
		<section className={styles.panel} aria-label="Product catalogue">
			<h2>Product catalogue</h2>
			<p className={styles.muted}>
				{c.modules.length} modules, {all.length} features from {c.source}. {built} of{' '}
				{all.length} features have code in a module; the rest are catalogued only.
			</p>
			{c.modules.map((m) => {
				const n = m.features.filter((f) => f.implemented_by.length > 0).length;
				return (
					<details key={m.id} data-module={m.id}>
						<summary className={styles.muted}>
							{m.name} · {m.features.length} features · {n} partly built
						</summary>
						<div className={styles.tableWrap}>
							<table className={`${styles.table} ${styles.catalogueTable}`}>
								<thead>
									<tr>
										<th scope="col">Code</th>
										<th scope="col">Feature</th>
										<th scope="col">Status</th>
										<th scope="col">Built in</th>
									</tr>
								</thead>
								<tbody>
									{m.features.map((f) => (
										<tr key={f.key} data-feature={f.key}>
											<td>{f.code}</td>
											<td>{f.name}</td>
											<td>
												<span
													className={
														f.status === 'PARTIAL'
															? styles.pillOn
															: styles.pill
													}
												>
													{STATUS[f.status] ?? f.status}
												</span>
											</td>
											<td className={styles.muted}>
												{f.implemented_by.join(', ') || '—'}
											</td>
										</tr>
									))}
								</tbody>
							</table>
						</div>
					</details>
				);
			})}
		</section>
	);
}
