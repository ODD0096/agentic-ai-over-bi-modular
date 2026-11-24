import { requireUser } from '@/auth/auth-guards';
import { WidgetLibrary } from '@/components/widgets/WidgetLibrary';

// The Widget Library (Step 02): governed finance widgets, discovered by question, previewed in the reader's own scope,
// saved or added to one of their dashboards. The API decides what each person may see.
export default async function WidgetsPage() {
	await requireUser();
	return <WidgetLibrary />;
}
