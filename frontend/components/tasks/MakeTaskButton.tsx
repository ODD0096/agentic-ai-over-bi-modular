'use client';

/* "Make a task" on a chat answer: a new task prefilled from the question and the answer, for the agent
   (or a colleague) to carry further. Opens the task in the overview once it is made. */

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { NewTaskDialog } from './NewTaskDialog';
import styles from './tasks.module.css';

export function MakeTaskButton({ question, answerText, className }: { question: string; answerText: string; className?: string }) {
	const router = useRouter();
	const [open, setOpen] = useState(false);
	const q = question.trim();
	const answer = answerText.replace(/```[\s\S]*?```/g, '').trim().slice(0, 2000);
	return (
		<>
			<button type="button" className={className ?? styles.makeTask} onClick={() => setOpen(true)}>
				Make a task
			</button>
			{open && (
				<NewTaskDialog
					initial={{
						title: q ? `Follow up: ${q}`.slice(0, 200) : '',
						description: `From the chat.\n\nQuestion: ${q}\n\nAnswer: ${answer}`,
						labels: ['Chat'],
						assignee: 'agent',
						start: false,
					}}
					onClose={() => setOpen(false)}
					onCreated={(t) => {
						setOpen(false);
						router.push(`/tasks?task=${t.id}`);
					}}
				/>
			)}
		</>
	);
}
