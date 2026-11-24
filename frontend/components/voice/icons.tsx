/* Line icons for voice mode (24 px grid, currentColor). */

const P = {
	width: 22,
	height: 22,
	viewBox: '0 0 24 24',
	fill: 'none',
	stroke: 'currentColor',
	strokeWidth: 1.8,
	strokeLinecap: 'round' as const,
	strokeLinejoin: 'round' as const,
	'aria-hidden': true,
};

export const MicIcon = () => (
	<svg {...P}>
		<rect x="9" y="3" width="6" height="11" rx="3" />
		<path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
	</svg>
);
export const MicOffIcon = () => (
	<svg {...P}>
		<path d="M15 9.3V6a3 3 0 0 0-5.7-1.3M9 9v2a3 3 0 0 0 4.6 2.5M5 11a7 7 0 0 0 11.2 5.6M19 11a7 7 0 0 1-.6 2.8M12 18v3M3 3l18 18" />
	</svg>
);
export const CaptionsIcon = () => (
	<svg {...P}>
		<rect x="3" y="5" width="18" height="14" rx="3" />
		<path d="M10.5 10.2a2.5 2.5 0 1 0 0 3.6M17.5 10.2a2.5 2.5 0 1 0 0 3.6" />
	</svg>
);
export const CloseIcon = () => (
	<svg {...P}>
		<path d="M6 6l12 12M18 6L6 18" />
	</svg>
);
export const SendIcon = () => (
	<svg {...P}>
		<path d="M12 19V5M6 11l6-6 6 6" />
	</svg>
);
export const SpeakerIcon = () => (
	<svg {...P} width={18} height={18}>
		<path d="M4 9v6h4l5 4V5L8 9H4z" />
		<path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12" />
	</svg>
);
export const StopIcon = () => (
	<svg {...P} width={18} height={18}>
		<rect x="6.5" y="6.5" width="11" height="11" rx="2" />
	</svg>
);
