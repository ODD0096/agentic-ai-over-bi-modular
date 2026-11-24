/* The dots: the assistant's avatar in ECL Narrator. A dot is a colour ring, a character, a pet or a
   picture the user uploaded. Every figure is drawn here in SVG (no image files): a soft "fluffy 3D"
   body (radial shading, a fur edge from a turbulence displacement, a contact shadow) with glossy
   oval eyes. All gradient and filter ids are scoped per avatar with useId, so many dots can share
   a page. The art reads from 24 px (chat avatar) to 200 px (preview): fine fur texture is only
   added from 56 px up. */

import { useId, type ReactNode } from 'react';

export type DotLook = { kind: 'color' | 'character' | 'pet' | 'upload'; id?: string; color?: string; src?: string };
export type DotColor = { id: string; name: string; color: string };
export type DotFigure = { id: string; name: string; color: string };

type Kit = { id: (s: string) => string; url: (s: string) => string; fine: boolean };
type FigureDef = DotFigure & { draw: (k: Kit) => ReactNode };

export const DOT_COLORS: DotColor[] = [
	{ id: 'violet', name: 'Violet', color: 'var(--ff-accent)' },
	{ id: 'lime', name: 'Lime', color: 'var(--ff-lime)' },
	{ id: 'sky', name: 'Sky', color: '#4CB8F5' },
	{ id: 'sun', name: 'Sun', color: '#F5C842' },
	{ id: 'orchid', name: 'Orchid', color: '#D178DC' },
	{ id: 'coral', name: 'Coral', color: '#FF7A59' },
	{ id: 'rose', name: 'Rose', color: '#F0629A' },
	{ id: 'mist', name: 'Mist', color: '#C3C8DA' },
];

// ---------------------------------------------------------------- helpers

const hex = (h: string) => {
	const s = h.replace('#', '');
	const f = s.length === 3 ? s.split('').map((c) => c + c).join('') : s;
	return [0, 2, 4].map((i) => parseInt(f.slice(i, i + 2), 16));
};
/** Mix a colour towards another (t = 0 keeps it, 1 is the other). */
const mix = (a: string, b: string, t: number) => {
	const x = hex(a);
	const y = hex(b);
	return `#${x.map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, '0')).join('')}`;
};

/** A gumdrop body: narrow round top, full bottom. */
const blob = (top: number, bottom: number, hw: number) => {
	const h = bottom - top;
	const c = 50;
	return (
		`M${c} ${top}C${c + hw * 0.62} ${top} ${c + hw} ${top + h * 0.42} ${c + hw} ${top + h * 0.68}` +
		`C${c + hw} ${top + h * 0.93} ${c + hw * 0.55} ${bottom} ${c} ${bottom}` +
		`C${c - hw * 0.55} ${bottom} ${c - hw} ${top + h * 0.93} ${c - hw} ${top + h * 0.68}` +
		`C${c - hw} ${top + h * 0.42} ${c - hw * 0.62} ${top} ${c} ${top}Z`
	);
};
/** A clockwise circle sub-path, so it unites with a body path under the nonzero rule. */
const circle = (cx: number, cy: number, r: number) =>
	`M${cx - r} ${cy}A${r} ${r} 0 1 1 ${cx + r} ${cy}A${r} ${r} 0 1 1 ${cx - r} ${cy}Z`;

const FROG = blob(32, 90, 40) + circle(32, 33, 12.5) + circle(68, 33, 12.5);
const HEART = 'M50 88C22 70 8 52 11 35C14 19 37 13 50 30C63 13 86 19 89 35C92 52 78 70 50 88Z';
const CLOUD =
	'M30 31C35 19 52 18 58 27C66 18 83 24 81 39C92 45 91 62 83 67C87 81 72 91 60 85C52 93 36 91 33 83C20 85 11 71 19 61C10 52 16 35 30 31Z';
const TRIANGLE = 'M50 18C58 18 92 74 88 84C85 90 15 90 12 84C8 74 42 18 50 18Z';
const CAT = blob(28, 90, 37) + 'M19 44L23 13L44 31Z' + 'M81 44L56 31L77 13Z';

/** Shared definitions of one avatar: the fur filter, the eye gloss, the contact shadow. */
function Defs({ k }: { k: Kit }) {
	return (
		<defs>
			<filter id={k.id('fur')} x="-0.1" y="-0.1" width="1.2" height="1.2" colorInterpolationFilters="sRGB">
				<feTurbulence type="fractalNoise" baseFrequency="0.75" numOctaves={2} seed={3} result="n" />
				<feDisplacementMap in="SourceGraphic" in2="n" scale={k.fine ? 3.2 : 2} xChannelSelector="R" yChannelSelector="G" result="d" />
				{k.fine ? (
					<>
						<feTurbulence type="fractalNoise" baseFrequency="1.25" numOctaves={2} seed={11} result="f0" />
						<feGaussianBlur in="f0" stdDeviation="0.2" result="f" />
						<feColorMatrix in="f" type="matrix" values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  1.1 0 0 0 -0.6" result="lt" />
						<feColorMatrix in="f" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  -1.1 0 0 0 0.42" result="dk" />
						<feComposite in="lt" in2="d" operator="in" result="lt2" />
						<feComposite in="dk" in2="d" operator="in" result="dk2" />
						<feMerge>
							<feMergeNode in="d" />
							<feMergeNode in="lt2" />
							<feMergeNode in="dk2" />
						</feMerge>
					</>
				) : null}
			</filter>
			<linearGradient id={k.id('eye')} x1="0" y1="0" x2="0" y2="1">
				<stop offset="0" stopColor="#3b3b48" />
				<stop offset="0.55" stopColor="#0b0b0f" />
				<stop offset="1" stopColor="#000" />
			</linearGradient>
			<linearGradient id={k.id('ink')} x1="0" y1="0" x2="0" y2="1">
				<stop offset="0" stopColor="#3a3a44" />
				<stop offset="1" stopColor="#060608" />
			</linearGradient>
			<linearGradient id={k.id('gold')} x1="0" y1="0" x2="0" y2="1">
				<stop offset="0" stopColor="#f7d36a" />
				<stop offset="1" stopColor="#c48a1c" />
			</linearGradient>
			<radialGradient id={k.id('sh')} cx="0.5" cy="0.5" r="0.5">
				<stop offset="0" stopColor="#0b0b0f" stopOpacity="0.32" />
				<stop offset="1" stopColor="#0b0b0f" stopOpacity="0" />
			</radialGradient>
		</defs>
	);
}

/** A furry body: shaded fill, a darker rim, and the fur edge, all displaced together. */
function Body({ k, n = '0', d, color, fur = true }: { k: Kit; n?: string; d: string; color: string; fur?: boolean }) {
	return (
		<>
			<defs>
				<radialGradient id={k.id(`b${n}`)} cx="0.36" cy="0.26" r="0.84">
					<stop offset="0" stopColor={mix(color, '#ffffff', 0.5)} />
					<stop offset="0.45" stopColor={color} />
					<stop offset="1" stopColor={mix(color, '#000000', 0.45)} />
				</radialGradient>
				<radialGradient id={k.id(`r${n}`)} cx="0.5" cy="0.42" r="0.62">
					<stop offset="0.7" stopColor="#000" stopOpacity="0" />
					<stop offset="1" stopColor="#000" stopOpacity="0.2" />
				</radialGradient>
			</defs>
			<g filter={fur ? k.url('fur') : undefined}>
				<path d={d} fill={k.url(`b${n}`)} />
				<path d={d} fill={k.url(`r${n}`)} />
			</g>
		</>
	);
}

function Eyes({ k, y, dx = 9, rx = 3.6, ry = 5.7, cx = 50 }: { k: Kit; y: number; dx?: number; rx?: number; ry?: number; cx?: number }) {
	return (
		<g>
			{[cx - dx, cx + dx].map((x) => (
				<g key={x}>
					<ellipse cx={x} cy={y} rx={rx} ry={ry} fill={k.url('eye')} />
					<ellipse cx={x - rx * 0.3} cy={y - ry * 0.45} rx={rx * 0.32} ry={ry * 0.22} fill="#fff" opacity="0.9" />
				</g>
			))}
		</g>
	);
}

/** Closed, smiling eyes. */
const ClosedEyes = ({ y, dx = 10, color = '#2b1d0e' }: { y: number; dx?: number; color?: string }) => (
	<path
		d={`M${50 - dx - 4.5} ${y}Q${50 - dx} ${y + 3.6} ${50 - dx + 4.5} ${y}M${50 + dx - 4.5} ${y}Q${50 + dx} ${y + 3.6} ${50 + dx + 4.5} ${y}`}
		stroke={color}
		strokeWidth="1.7"
		strokeLinecap="round"
		fill="none"
	/>
);

function Sunglasses({ k, y, dx = 10, rx = 8.6, ry = 6.6 }: { k: Kit; y: number; dx?: number; rx?: number; ry?: number }) {
	return (
		<g>
			<path d={`M${50 - dx + rx - 1} ${y - 1.5}Q50 ${y - 3.5} ${50 + dx - rx + 1} ${y - 1.5}`} stroke="#0b0b0f" strokeWidth="1.8" fill="none" />
			{[50 - dx, 50 + dx].map((x) => (
				<g key={x}>
					<ellipse cx={x} cy={y} rx={rx} ry={ry} fill={k.url('ink')} />
					<path d={`M${x - rx * 0.55} ${y - ry * 0.25}Q${x - rx * 0.2} ${y - ry * 0.75} ${x + rx * 0.25} ${y - ry * 0.6}`} stroke="#fff" strokeOpacity="0.45" strokeWidth="1.2" strokeLinecap="round" fill="none" />
				</g>
			))}
		</g>
	);
}

function RoundGlasses({ y, dx = 10.5, r = 8.4, color = '#2b1d0e' }: { y: number; dx?: number; r?: number; color?: string }) {
	return (
		<g fill="none" stroke={color} strokeWidth="2">
			<circle cx={50 - dx} cy={y} r={r} fill="#fff" fillOpacity="0.14" />
			<circle cx={50 + dx} cy={y} r={r} fill="#fff" fillOpacity="0.14" />
			<path d={`M${50 - dx + r} ${y - 1}Q50 ${y - 3.2} ${50 + dx - r} ${y - 1}`} />
			<path d={`M${50 - dx - r} ${y - 1}L${50 - dx - r - 7} ${y - 3}M${50 + dx + r} ${y - 1}L${50 + dx + r + 7} ${y - 3}`} strokeLinecap="round" />
		</g>
	);
}

function BowTie({ y, color = '#141418' }: { y: number; color?: string }) {
	return (
		<g fill={color}>
			<path d={`M50 ${y}L36 ${y - 7.5}Q34 ${y} 36 ${y + 7.5}Z`} />
			<path d={`M50 ${y}L64 ${y - 7.5}Q66 ${y} 64 ${y + 7.5}Z`} />
			<rect x="46.6" y={y - 3.6} width="6.8" height="7.2" rx="2" />
			<path d={`M39 ${y - 3}L44 ${y - 1}`} stroke="#fff" strokeOpacity="0.25" strokeWidth="1" strokeLinecap="round" />
		</g>
	);
}

// ---------------------------------------------------------------- characters

export const DOT_CHARACTERS: (DotFigure & { draw: FigureDef['draw'] })[] = [
	{
		id: 'nova',
		name: 'Nova',
		color: 'var(--ff-accent)',
		draw: (k) => (
			<>
				<Body k={k} d={blob(18, 90, 38)} color="#6A12F0" />
				<Eyes k={k} y={57} />
				<path d="M72 4.5C73.2 10.6 74.4 11.8 80.5 13C74.4 14.2 73.2 15.4 72 21.5C70.8 15.4 69.6 14.2 63.5 13C69.6 11.8 70.8 10.6 72 4.5Z" fill="var(--ff-lime)" />
				<path d="M84 21C84.6 24 85.2 24.6 88.2 25.2C85.2 25.8 84.6 26.4 84 29.4C83.4 26.4 82.8 25.8 79.8 25.2C82.8 24.6 83.4 24 84 21Z" fill="var(--ff-lime)" />
			</>
		),
	},
	{
		id: 'noor',
		name: 'Noor',
		color: '#2F7BEA',
		draw: (k) => (
			<>
				<Body k={k} d={blob(30, 90, 36)} color="#2F7BEA" />
				<Eyes k={k} y={61} />
				<defs>
					<linearGradient id={k.id('gh')} x1="0" y1="0" x2="1" y2="1">
						<stop offset="0" stopColor="#ffffff" />
						<stop offset="1" stopColor="#d9dee9" />
					</linearGradient>
				</defs>
				{/* ghutra: a white cloth over the head, draped down both sides */}
				<path
					d="M50 16C72 16 86 31 87.5 50C89 64 91.5 77 94 88Q86 93 79 88C77.5 77 75.5 66 73 57C70 46 61 41.5 50 41.5C39 41.5 30 46 27 57C24.5 66 22.5 77 21 88Q14 93 6 88C8.5 77 11 64 12.5 50C14 31 28 16 50 16Z"
					fill={k.url('gh')}
					stroke="#c4cad8"
					strokeWidth="0.6"
				/>
				<path d="M17 54Q15 71 14 87M83 54Q85 71 86 87M23 44Q19.5 58 18.5 74M77 44Q80.5 58 81.5 74" stroke="#c9cfdc" strokeWidth="1" fill="none" strokeLinecap="round" />
				{/* agal: the black double cord around the crown */}
				<ellipse cx="50" cy="31" rx="28.5" ry="5.8" fill="none" stroke={k.url('ink')} strokeWidth="3.1" />
				<ellipse cx="50" cy="35.4" rx="31" ry="6.1" fill="none" stroke={k.url('ink')} strokeWidth="2.9" />
			</>
		),
	},
	{
		id: 'zaytoon',
		name: 'Zaytoon',
		color: '#6DBE3A',
		draw: (k) => (
			<>
				<defs>
					<pattern id={k.id('kef')} width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
						<rect width="5" height="5" fill="#fbf7f2" />
						<rect width="2.5" height="2.5" fill="#d7263d" />
						<rect x="2.5" y="2.5" width="2.5" height="2.5" fill="#d7263d" />
					</pattern>
					<linearGradient id={k.id('fold')} x1="0" y1="0" x2="0" y2="1">
						<stop offset="0" stopColor="#000" stopOpacity="0" />
						<stop offset="1" stopColor="#000" stopOpacity="0.22" />
					</linearGradient>
				</defs>
				<Body k={k} d={FROG} color="#6DBE3A" />
				{[32, 68].map((x) => (
					<g key={x}>
						<circle cx={x} cy={32} r={7.8} fill="#fff" />
						<ellipse cx={x} cy={33} rx={4} ry={4.6} fill={k.url('eye')} />
						<ellipse cx={x - 1.3} cy={31} rx={1.3} ry={1} fill="#fff" opacity="0.9" />
					</g>
				))}
				<path d="M41 62Q50 68 59 62" stroke="#2f6a17" strokeWidth="1.6" strokeLinecap="round" fill="none" />
				{/* keffiyeh scarf around the neck */}
				<path d="M11 70Q50 85 89 70L91 80Q50 97 9 80Z" fill={k.url('kef')} />
				<path d="M11 70Q50 85 89 70L91 80Q50 97 9 80Z" fill={k.url('fold')} />
				<path d="M60 82L71 98L53 95Z" fill={k.url('kef')} />
				<path d="M60 82L71 98L53 95Z" fill={k.url('fold')} />
				<path d="M54 96.5L53 99M58 97.3L57.4 99.8M62 97.8L61.8 100M66 98.2L66.2 100.4" stroke="#d7263d" strokeWidth="0.9" strokeLinecap="round" />
			</>
		),
	},
	{
		id: 'qamar',
		name: 'Qamar',
		color: '#F4B223',
		draw: (k) => (
			<>
				<defs>
					<linearGradient id={k.id('cap')} x1="0" y1="0" x2="1" y2="1">
						<stop offset="0" stopColor="#fffaf0" />
						<stop offset="1" stopColor="#e5d8bb" />
					</linearGradient>
				</defs>
				<Body k={k} d={blob(30, 90, 37)} color="#F4B223" />
				<ClosedEyes y={61} dx={10.5} />
				<RoundGlasses y={61} />
				{/* taqiyah: an embroidered cap */}
				<path d="M22.5 42C22.5 19.5 77.5 19.5 77.5 42C64 37.5 36 37.5 22.5 42Z" fill={k.url('cap')} stroke="#d8c9a4" strokeWidth="0.6" />
				<path d="M24 38.6C38 34.6 62 34.6 76 38.6" stroke="#c9a14f" strokeWidth="1.3" strokeDasharray="1.6 1.3" fill="none" />
				{[31, 40.5, 50, 59.5, 69].map((x, i) => (
					<path key={x} d={`M${x} ${i % 2 ? 27.5 : 28.5}l2.2 2.4l-2.2 2.4l-2.2 -2.4Z`} fill="none" stroke="#c9a14f" strokeWidth="0.8" />
				))}
				<circle cx="50" cy="22.6" r="1.4" fill="#c9a14f" />
			</>
		),
	},
	{
		id: 'rimal',
		name: 'Rimal',
		color: '#E9408E',
		draw: (k) => (
			<>
				<defs>
					<linearGradient id={k.id('sha')} x1="0" y1="0" x2="1" y2="1">
						<stop offset="0" stopColor="#fbf4e6" />
						<stop offset="1" stopColor="#e2d0b0" />
					</linearGradient>
					<mask id={k.id('face')}>
						<rect width="100" height="100" fill="#fff" />
						<ellipse cx="50" cy="67" rx="21" ry="25.5" fill="#000" />
					</mask>
					<clipPath id={k.id('wrap')}>
						<path d="M50 16C72 16 86.5 32 86.5 53C86.5 66 84 75 78 81Q50 88 22 81C16 75 13.5 66 13.5 53C13.5 32 28 16 50 16Z" />
					</clipPath>
				</defs>
				<Body k={k} d={blob(28, 90, 37)} color="#E9408E" />
				<Sunglasses k={k} y={64} dx={10} />
				{/* shayla: a cream wrap framing the face */}
				<path
					d="M50 16C72 16 86.5 32 86.5 53C86.5 66 84 75 78 81Q50 88 22 81C16 75 13.5 66 13.5 53C13.5 32 28 16 50 16Z"
					fill={k.url('sha')}
					mask={k.url('face')}
				/>
				<g clipPath={k.url('wrap')}>
					<ellipse cx="50" cy="67" rx="21" ry="25.5" fill="none" stroke="#d1a13c" strokeWidth="1.5" strokeDasharray="2.2 1.2" />
				</g>
				<path d="M19.5 46Q17 60 19.5 76M80.5 46Q83 60 80.5 76M28 29Q37 22 47 21" stroke="#d6c5a4" strokeWidth="1" fill="none" strokeLinecap="round" />
				<path d="M17 70C21 81 29 87 41 89.5L38.5 95.5C25 93 16 85 13 73Z" fill={k.url('sha')} stroke="#d6c5a4" strokeWidth="0.6" />
				<path d="M17.5 76C22 84 29 88.5 39 91" stroke="#d1a13c" strokeWidth="1.2" strokeDasharray="2 1.2" fill="none" />
			</>
		),
	},
	{
		id: 'tarbush',
		name: 'Tarbush',
		color: '#8F3BEF',
		draw: (k) => (
			<>
				<defs>
					<linearGradient id={k.id('fez')} x1="0" y1="0" x2="1" y2="0">
						<stop offset="0" stopColor="#d9395a" />
						<stop offset="1" stopColor="#930f2e" />
					</linearGradient>
				</defs>
				<Body k={k} d={blob(34, 90, 37)} color="#8F3BEF" />
				<Eyes k={k} y={63} />
				{/* tarbush with a gold tassel */}
				<path d="M30.5 37L36 12.5C44 10 56 10 64 12.5L69.5 37C57.5 41.5 42.5 41.5 30.5 37Z" fill={k.url('fez')} />
				<path d="M31.6 32C43.5 35.6 56.5 35.6 68.4 32L69.5 37C57.5 41.5 42.5 41.5 30.5 37Z" fill="#000" opacity="0.14" />
				<ellipse cx="50" cy="12.2" rx="14" ry="3" fill="#86102b" />
				<path d="M50 11.5C58 9 66 11 68.5 16C70.3 20 71.3 24.5 72 28.5" stroke="#e0a82e" strokeWidth="1.7" fill="none" strokeLinecap="round" />
				<circle cx="72" cy="29.5" r="2.4" fill={k.url('gold')} />
				<path d="M69 31L75 31L77.6 47L66.4 47Z" fill={k.url('gold')} />
				<path d="M68.4 32.5L67.6 46.5M70.3 32.5L70 46.5M72 32.5V46.5M73.7 32.5L74 46.5M75.6 32.5L76.4 46.5" stroke="#a8730f" strokeWidth="0.5" />
			</>
		),
	},
	{
		id: 'beret',
		name: 'Bleu',
		color: '#2F5BEA',
		draw: (k) => (
			<>
				<Body k={k} d={CLOUD} color="#2F5BEA" />
				<ellipse cx="42" cy="56" rx="2.7" ry="3.4" fill={k.url('eye')} />
				<ellipse cx="58" cy="56" rx="2.7" ry="3.4" fill={k.url('eye')} />
				<ellipse cx="50" cy="64" rx="1.6" ry="1.1" fill="#0b0b0f" opacity="0.75" />
				<g transform="rotate(-14 46 25)">
					<ellipse cx="46" cy="26" rx="26" ry="8.8" fill={k.url('ink')} />
					<ellipse cx="44" cy="22.5" rx="15" ry="3.6" fill="#fff" opacity="0.1" />
					<path d="M46 17.5L47.4 12" stroke="#141418" strokeWidth="2.4" strokeLinecap="round" />
				</g>
			</>
		),
	},
	{
		id: 'professor',
		name: 'Professor',
		color: '#F6C62F',
		draw: (k) => (
			<>
				<Body k={k} d={TRIANGLE} color="#F6C62F" />
				<ClosedEyes y={57} dx={10} color="#1d1406" />
				<RoundGlasses y={57} dx={10} r={7.6} color="#141414" />
				<BowTie y={85} />
			</>
		),
	},
	{
		id: 'heart',
		name: 'Heart',
		color: '#C21FD6',
		draw: (k) => (
			<>
				<Body k={k} d={HEART} color="#C21FD6" />
				<Sunglasses k={k} y={46} dx={12} rx={9.4} ry={7} />
			</>
		),
	},
	{
		id: 'frog',
		name: 'Ribbit',
		color: '#A6E22E',
		draw: (k) => (
			<>
				<Body k={k} d={FROG} color="#A6E22E" />
				{[32, 68].map((x) => (
					<g key={x}>
						<ellipse cx={x} cy={33} rx={4.2} ry={5} fill={k.url('eye')} />
						<ellipse cx={x - 1.3} cy={30.8} rx={1.3} ry={1.1} fill="#fff" opacity="0.9" />
					</g>
				))}
				<path d="M42 62Q50 67 58 62" stroke="#4f7a12" strokeWidth="1.5" strokeLinecap="round" fill="none" />
				<BowTie y={81} />
			</>
		),
	},
];

// ---------------------------------------------------------------- pets

export const DOT_PETS: (DotFigure & { draw: FigureDef['draw'] })[] = [
	{
		id: 'falcon',
		name: 'Saqr',
		color: '#8B6A4E',
		draw: (k) => (
			<>
				<Body k={k} d={blob(24, 90, 35)} color="#8B6A4E" />
				<path d="M17 55C12 70 18 84 31 89C27 76 25 66 23 53Z" fill="#5e4430" opacity="0.85" />
				<path d="M83 55C88 70 82 84 69 89C73 76 75 66 77 53Z" fill="#5e4430" opacity="0.85" />
				<ellipse cx="50" cy="73" rx="19" ry="15" fill="#efe2cc" />
				{[
					[44, 68],
					[56, 68],
					[50, 74],
					[42, 79],
					[58, 79],
				].map(([x, y]) => (
					<path key={`${x}-${y}`} d={`M${x - 2.2} ${y}l2.2 2l2.2 -2`} stroke="#8b6a4e" strokeWidth="1" fill="none" strokeLinecap="round" />
				))}
				{/* falconry hood with a plume */}
				<path d="M27.5 37C27.5 18 72.5 18 72.5 37C64 33.5 36 33.5 27.5 37Z" fill="#a3462f" />
				<path d="M28.6 35.6C40 32 60 32 71.4 35.6" stroke="#e2b04a" strokeWidth="1.3" fill="none" />
				<path d="M50 21C48 14 44 10.5 39.5 9.5M50 21C50 13 51 9 53.5 6M50 21C53 15 57 12 61.5 11.5" stroke="#e7b347" strokeWidth="1.7" fill="none" strokeLinecap="round" />
				<Eyes k={k} y={46} dx={10} rx={3.3} ry={4.6} />
				<path d="M45.6 52.5C45.6 49.4 54.4 49.4 54.4 52.5C54.4 56.8 51.4 60 49 61.2C50 58.2 48 56 45.6 52.5Z" fill="#f0b53a" />
				<path d="M49 61.2C50 58.2 49.6 57.4 48.2 56.2" stroke="#7a5212" strokeWidth="0.8" fill="none" />
			</>
		),
	},
	{
		id: 'camel',
		name: 'Jamal',
		color: '#D8A35A',
		draw: (k) => (
			<>
				<ellipse cx="19" cy="38" rx="7" ry="3.8" transform="rotate(-24 19 38)" fill="#b9853f" />
				<ellipse cx="81" cy="38" rx="7" ry="3.8" transform="rotate(24 81 38)" fill="#b9853f" />
				<Body k={k} d={blob(24, 90, 36)} color="#D8A35A" />
				{[42, 47, 52, 57].map((x, i) => (
					<circle key={x} cx={x + 0.5} cy={i % 2 ? 24.5 : 26} r={3.6} fill="#9a6a32" />
				))}
				<ellipse cx="50" cy="73" rx="19" ry="13" fill="#f0d3a2" />
				<path d="M43 69.5Q44.8 71.5 46.6 69.5M53.4 69.5Q55.2 71.5 57 69.5" stroke="#6b4a26" strokeWidth="1.3" fill="none" strokeLinecap="round" />
				<path d="M44 78.5Q50 82 56 78.5" stroke="#6b4a26" strokeWidth="1.3" fill="none" strokeLinecap="round" />
				<Eyes k={k} y={52} dx={11} rx={3.3} ry={4.6} />
				<path d="M35.8 49L33.6 47.3M36.9 47.6L35.4 45.4M38.6 47L38 44.6M64.2 49L66.4 47.3M63.1 47.6L64.6 45.4M61.4 47L62 44.6" stroke="#3a2a18" strokeWidth="1" strokeLinecap="round" />
			</>
		),
	},
	{
		id: 'oryx',
		name: 'Maha',
		color: '#EFEAE0',
		draw: (k) => (
			<>
				<g fill="#2c2622">
					<path d="M38.5 30L28.4 1.4L31 0.8L42.6 28.4Z" />
					<path d="M61.5 30L71.6 1.4L69 0.8L57.4 28.4Z" />
				</g>
				<path d="M31.2 10L33.6 9.2M33 15L35.6 14.2M35 20.6L37.6 19.8M68.8 10L66.4 9.2M67 15L64.4 14.2M65 20.6L62.4 19.8" stroke="#6d625a" strokeWidth="0.8" />
				<ellipse cx="17" cy="42" rx="7.5" ry="3.6" transform="rotate(-18 17 42)" fill="#e5ded1" />
				<ellipse cx="83" cy="42" rx="7.5" ry="3.6" transform="rotate(18 83 42)" fill="#e5ded1" />
				<Body k={k} d={blob(28, 90, 35)} color="#EFEAE0" />
				{/* the oryx's face mask */}
				<path d="M21 53C29 46.5 71 46.5 79 53C75 60.5 63 59 56.5 57L54.5 77C52.6 81 47.4 81 45.5 77L43.5 57C37 59 25 60.5 21 53Z" fill="#6a5243" />
				<ellipse cx="36" cy="53" rx="4.9" ry="6" fill="#f3eee6" />
				<ellipse cx="64" cy="53" rx="4.9" ry="6" fill="#f3eee6" />
				<Eyes k={k} y={53} dx={14} rx={3.2} ry={4.4} />
				<ellipse cx="50" cy="79" rx="4.4" ry="2.4" fill="#2c2622" />
			</>
		),
	},
	{
		id: 'cat',
		name: 'Bisa',
		color: '#A3ABBE',
		draw: (k) => (
			<>
				<Body k={k} d={CAT} color="#A3ABBE" />
				<path d="M25 37L27 20.5L37.4 30Z" fill="#f2a7b8" />
				<path d="M75 37L62.6 30L73 20.5Z" fill="#f2a7b8" />
				<Eyes k={k} y={57} dx={11} />
				<path d="M47.6 64.6L52.4 64.6L50 67.4Z" fill="#e8889b" />
				<path d="M50 67.4Q48 70.2 45.4 69.2M50 67.4Q52 70.2 54.6 69.2" stroke="#4f5465" strokeWidth="1" fill="none" strokeLinecap="round" />
				<path d="M39 67L24 64M39 69.5L24 71M61 67L76 64M61 69.5L76 71" stroke="#4f5465" strokeWidth="0.75" strokeOpacity="0.75" strokeLinecap="round" />
			</>
		),
	},
];

export const DEFAULT_LOOK: DotLook = { kind: 'character', id: 'nova' };

const FIGURES: Record<string, DotFigure & { draw: FigureDef['draw'] }> = Object.fromEntries(
	[...DOT_CHARACTERS, ...DOT_PETS].map((f) => [f.id, f]),
);

/** The name of a look, for labels and alt text. */
export function dotName(look: DotLook | null | undefined): string {
	if (!look) return dotName(DEFAULT_LOOK);
	if (look.kind === 'upload') return 'Your picture';
	if (look.kind === 'color') return DOT_COLORS.find((c) => c.id === look.id || c.color === look.color)?.name ?? 'Colour dot';
	return FIGURES[look.id ?? '']?.name ?? dotName(DEFAULT_LOOK);
}

/** Two looks are the same choice. */
export function sameLook(a: DotLook | null | undefined, b: DotLook | null | undefined): boolean {
	if (!a || !b || a.kind !== b.kind) return false;
	if (a.kind === 'upload') return !!a.src && a.src === b.src;
	if (a.kind === 'color') return (a.id ?? a.color) === (b.id ?? b.color);
	return a.id === b.id;
}

function Ring({ k, color }: { k: Kit; color: string }) {
	return (
		<>
			<defs>
				<radialGradient id={k.id('ring')} cx="0.36" cy="0.28" r="0.8">
					<stop offset="0" stopColor={mix(color, '#ffffff', 0.45)} />
					<stop offset="0.5" stopColor={color} />
					<stop offset="1" stopColor={mix(color, '#000000', 0.32)} />
				</radialGradient>
			</defs>
			<path d={`${circle(50, 48, 38)}M50 33A15 15 0 1 0 50 63A15 15 0 1 0 50 33Z`} fill={k.url('ring')} fillRule="evenodd" />
			<circle cx="50" cy="48" r="15.6" fill="none" stroke="#000" strokeOpacity="0.14" strokeWidth="1.6" />
			<path d="M24 34A30 30 0 0 1 44 15" stroke="#fff" strokeOpacity="0.35" strokeWidth="3" strokeLinecap="round" fill="none" />
		</>
	);
}

/** One dot, from 24 px to 200 px. Unknown ids fall back to the default character. */
export function DotAvatar({ look, size = 40, title, className }: { look?: DotLook | null; size?: number; title?: string; className?: string }) {
	const uid = `dot${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`;
	const l = look ?? DEFAULT_LOOK;
	const label = title ?? dotName(l);
	if (l.kind === 'upload' && l.src) {
		return (
			// eslint-disable-next-line @next/next/no-img-element -- a data URL the user chose; no optimisation applies
			<img
				src={l.src}
				alt={label}
				width={size}
				height={size}
				className={className}
				style={{ width: size, height: size, borderRadius: '50%', objectFit: 'cover', display: 'block', flex: 'none' }}
			/>
		);
	}
	const k: Kit = { id: (s) => `${uid}-${s}`, url: (s) => `url(#${uid}-${s})`, fine: size >= 56 };
	let art: ReactNode;
	if (l.kind === 'color') {
		const c = DOT_COLORS.find((x) => x.id === l.id)?.color ?? l.color ?? DOT_COLORS[0].color;
		art = <Ring k={k} color={c} />;
	} else {
		art = (FIGURES[l.id ?? ''] ?? FIGURES[DEFAULT_LOOK.id!]).draw(k);
	}
	return (
		<svg
			viewBox="0 0 100 100"
			width={size}
			height={size}
			role="img"
			aria-label={label}
			className={className}
			style={{ display: 'block', flex: 'none', overflow: 'visible' }}
		>
			<Defs k={k} />
			<ellipse cx="50" cy="93" rx={l.kind === 'color' ? 26 : 31} ry="4.6" fill={k.url('sh')} />
			{art}
		</svg>
	);
}
