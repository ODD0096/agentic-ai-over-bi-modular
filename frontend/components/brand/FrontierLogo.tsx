/* The AI Finance Cockpit logo (owner, 18 Nov 2026: public/brand/ai-finance-cockpit-logo.png): the faceted charcoal and
   yellow emblem of the earlier Frontier Finance logo with the AI FINANCE / COCKPIT wordmark, placed as in the owner's
   file. The wordmark is text in the theme's ink, so it reads in dark mode. */

import { LOGO_BODY, LOGO_VIEWBOX } from './logo-body';

export function FrontierLogo({ size = 30, className }: { size?: number; className?: string }) {
	// the file's aspect is 1550 × 462; `size` is the emblem's height
	const h = size * 1.15;
	return (
		<span className={`ff-logo ${className ?? ''}`} role="img" aria-label="AI Finance Cockpit">
			<svg
				height={h}
				width={(h * 1550) / 462}
				viewBox={LOGO_VIEWBOX}
				aria-hidden="true"
				dangerouslySetInnerHTML={{ __html: LOGO_BODY }}
			/>
		</span>
	);
}
