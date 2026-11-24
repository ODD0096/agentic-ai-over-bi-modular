import { redirect } from 'next/navigation';

// The agent task list is folded into Work, shown as "Agent tasks" (owner, 12 Nov 2026). A single old task
// (/tasks/<id>) still opens; the list sends people to Agent tasks. TasksView stays in components/tasks.
export default function TasksPage() {
	redirect('/work');
}
