'use client';

/* A task on a page of its own (a link to share or keep open beside the overview). */

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { tasksApi } from './api';
import { TaskDetail } from './TaskDetail';
import type { Person } from './types';
import styles from './tasks.module.css';

export function TaskPage({ id }: { id: number }) {
	const [people, setPeople] = useState<Person[]>([]);
	useEffect(() => {
		tasksApi
			.list('mine')
			.then((d) => setPeople(d.people))
			.catch(() => setPeople([]));
	}, []);
	return (
		<div className={styles.page}>
			<div className={styles.inner}>
				<nav className={styles.crumbs} aria-label="Breadcrumb">
					<Link href="/tasks">Tasks</Link>
					<span aria-hidden>›</span>
					<span>Task {id}</span>
				</nav>
				<TaskDetail id={id} people={people} full />
			</div>
		</div>
	);
}
