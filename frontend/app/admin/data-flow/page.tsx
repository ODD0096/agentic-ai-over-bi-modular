import { Suspense } from 'react';
import { FlowExplorer } from '@/components/admin/flow/FlowExplorer';

// Admin → Data operations → Data & AI Flow Explorer; the view and its selection live in the URL (deep links from Agent
// Studio and module pages), which useSearchParams reads inside this Suspense boundary.
export default function AdminDataFlowPage() {
	return (
		<Suspense fallback={null}>
			<FlowExplorer />
		</Suspense>
	);
}
