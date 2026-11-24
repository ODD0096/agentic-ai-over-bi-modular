/* Admin → Modules → AI Cockpit: its settings as page-level tabs. The Morning brief is one of them (Governance master
   spec, section 2): it has no sidebar row of its own, and its old URL (/admin/morning-brief) is this tab. */

import Link from 'next/link';

const TABS = [
	{ href: '/admin/cockpit', label: 'AI Cockpit' },
	{ href: '/admin/morning-brief', label: 'Morning brief' },
] as const;

export function CockpitTabs({ current }: { current: (typeof TABS)[number]['href'] }) {
	return (
		<nav
			aria-label="AI Cockpit settings"
			className="overflow-x-auto px-[clamp(14px,3vw,36px)] pt-[18px]"
		>
			<ul className="m-0 flex list-none gap-1 border-b border-[var(--a-line)] p-0">
				{TABS.map((t) => {
					const on = t.href === current;
					return (
						<li key={t.href} className="flex-none">
							<Link
								href={t.href}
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
	);
}
