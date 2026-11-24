/* The Governance page frame (master spec section 3, PROMPT 01): breadcrumb, title, page-level tabs (?tab=, so a tab
   can be shared as a link), then the tab. A tab either embeds an existing screen (AI refresh), or lists the existing
   screens that cover it and says honestly what is not built yet. No health figure is drawn: nothing here is a row. */

import Link from 'next/link';
import type { ReactNode } from 'react';
import { PageHeader } from '@/components/work/ui';
import { AdminRefresh } from '@/components/admin/AdminRefresh';
import type { GovLink, GovSection, GovTab } from './sections';
import styles from '../admin.module.css';

export function GovernanceCrumb({ section }: { section?: string }) {
	return (
		<nav aria-label="You are here" className="self-start text-[12px] text-[var(--a-muted)]">
			<ol className="m-0 flex list-none flex-wrap gap-1.5 p-0">
				<li>
					<Link href="/admin" className="text-inherit no-underline hover:underline">
						Admin
					</Link>
				</li>
				<li aria-hidden>/</li>
				<li>
					{section ? (
						<Link
							href="/admin/governance"
							className="text-inherit no-underline hover:underline"
						>
							Governance
						</Link>
					) : (
						<span aria-current="page">Governance</span>
					)}
				</li>
				{section && (
					<>
						<li aria-hidden>/</li>
						<li aria-current="page" className="text-[var(--a-text-2)]">
							{section}
						</li>
					</>
				)}
			</ol>
		</nav>
	);
}

/** The honest empty state: a part of the spec that is not built, and no value pretending it is. */
export function NotBuilt({ children }: { children: ReactNode }) {
	return (
		<section
			aria-label="Not built yet"
			className="flex flex-col gap-1.5 rounded-[10px] border border-dashed border-[var(--a-line-2)] p-4"
		>
			<p className="m-0 text-[11.5px] font-semibold tracking-[0.04em] text-[var(--a-muted)] uppercase">
				Not built yet · NOT_VERIFIED
			</p>
			<p className="m-0 max-w-[72ch] leading-normal text-[var(--a-text-2)]">{children}</p>
		</section>
	);
}

export function GovLinks({ links, title }: { links: GovLink[]; title: string }) {
	if (links.length === 0) return null;
	return (
		<section className={styles.panel} aria-label={title}>
			<h2>{title}</h2>
			<ul className="m-0 flex list-none flex-col p-0">
				{links.map((l) => (
					<li
						key={`${l.href}-${l.label}`}
						className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-t border-[var(--a-line)] py-2.5 first:border-t-0"
					>
						<span className="min-w-0 text-[var(--a-text-2)]">{l.what}</span>
						<Link
							href={l.href}
							className="font-medium text-[var(--a-text)] underline-offset-2 hover:underline"
						>
							{l.label} →
						</Link>
					</li>
				))}
			</ul>
		</section>
	);
}

function TabBody({ tab }: { tab: GovTab }) {
	if (tab.embed === 'ai-refresh') return <AdminRefresh />;
	return (
		<div className="flex flex-col gap-4 pt-1">
			<GovLinks links={tab.links} title="Where this is today" />
			{tab.notBuilt && <NotBuilt>{tab.notBuilt}</NotBuilt>}
		</div>
	);
}

export function GovernanceFrame({ section, tab }: { section: GovSection; tab: GovTab }) {
	// the AI refresh tab is an existing screen with its own title: the frame does not draw a second one
	const embedded = !!tab.embed;
	return (
		<div className={embedded ? 'flex flex-col' : styles.page}>
			<div
				className={`flex flex-col gap-3 ${embedded ? 'px-[clamp(14px,3vw,36px)] pt-[22px]' : ''}`}
			>
				<GovernanceCrumb section={section.title} />
				{!embedded && <PageHeader title={section.title} sub={section.sub} />}
				<nav aria-label={`${section.title} tabs`} className="-mx-1 overflow-x-auto">
					<ul className="m-0 flex list-none gap-1 border-b border-[var(--a-line)] p-0 px-1">
						{section.tabs.map((t) => {
							const on = t.key === tab.key;
							return (
								<li key={t.key} className="flex-none">
									<Link
										href={`/admin/governance/${section.slug}?tab=${t.key}`}
										aria-current={on ? 'page' : undefined}
										className={`-mb-px block border-b-2 px-2.5 py-2 text-[12.5px] font-medium whitespace-nowrap no-underline ${
											on
												? 'border-[var(--ff-accent,currentColor)] text-[var(--a-text)]'
												: 'border-transparent text-[var(--a-muted)] hover:text-[var(--a-text)]'
										}`}
									>
										{t.label}
									</Link>
								</li>
							);
						})}
					</ul>
				</nav>
			</div>
			<TabBody tab={tab} />
		</div>
	);
}
