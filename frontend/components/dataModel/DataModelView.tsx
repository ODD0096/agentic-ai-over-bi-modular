import Link from 'next/link';
import { Icon, IconName } from '@/common/icons';
import styles from './dataModel.module.css';

/* Settings → Data model: the screens that show how the agent understands the bank's data. They are
   kept out of the main menu (Ask, Analyse, Work) because most people never need them. */

const SCREENS: { href: string; icon: IconName; name: string; text: string }[] = [
	{ href: '/discovery', icon: IconName.Discovery, name: 'Discovery', text: 'The tables, columns and links the agent found in your databases, and how it describes them.' },
	{ href: '/terms', icon: IconName.Terms, name: 'Terms', text: 'The business glossary: what ECL, EAD, Stage 2 and the other terms mean in your data.' },
	{ href: '/analysis', icon: IconName.ChartBar, name: 'Analysis', text: 'Saved SQL analyses the agent can reuse when it answers a question.' },
	{ href: '/exploration', icon: IconName.Exploration, name: 'Exploration', text: 'The data model as a graph: tables, terms and how they connect.' },
];

export function DataModelView() {
	return (
		<div className={styles.page}>
			<div className={styles.inner}>
				<header>
					<h1 className={styles.h1}>Data model</h1>
					<p className={styles.sub}>How your agent understands the bank’s data. Look here when an answer uses the wrong table or term.</p>
				</header>
				<ul className={styles.grid}>
					{SCREENS.map((s) => (
						<li key={s.href}>
							<Link href={s.href} className={styles.card}>
								<span className={styles.icon} aria-hidden>
									<Icon name={s.icon} className="h-5 w-5" />
								</span>
								<b>{s.name}</b>
								<span className={styles.text}>{s.text}</span>
								<span className={styles.open} aria-hidden>
									Open →
								</span>
							</Link>
						</li>
					))}
				</ul>
			</div>
		</div>
	);
}
