import type { Catalog } from '@/components/packs/tiles';

type Dashboard = Catalog['dashboards'][number];
type Option = Catalog['periods'][number] & { aliases?: string[] };
type Destination = { title: string; href: string; aliases: string[]; dashboard?: Dashboard };

export type PersonalDashboard = { id: number; title: string };
export type Workspace = { id: string; name: string };
export type JarvisResult =
	| { kind: 'open'; href: string; title: string; scope: string[] }
	| { kind: 'clarify'; message: string };

const pages: Destination[] = [
	{ title: 'AI Cockpit', href: '/home', aliases: ['home', 'cockpit'] },
	{ title: 'All dashboards', href: '/dashboards', aliases: ['dashboards', 'dashboard gallery'] },
	{ title: 'Work', href: '/work', aliases: ['work inbox', 'my work', 'review inbox'] },
	{ title: 'Workspaces', href: '/projects', aliases: ['projects', 'workspace list'] },
	{ title: 'Reports', href: '/reports', aliases: ['report library'] },
	{ title: 'Canvas', href: '/spaces', aliases: ['spaces'] },
	{ title: 'Automations', href: '/automations', aliases: [] },
	{ title: 'Data catalog', href: '/data', aliases: ['data catalogue'] },
	{ title: 'Ontology explorer', href: '/exploration', aliases: ['ontology'] },
	{ title: 'Chief of Staff', href: '/chat', aliases: ['chat'] },
];

const dashboardAliases: Record<string, string[]> = {
	'fpa-performance': [
		'performance',
		'performance dashboard',
		'variance dashboard',
		'actuals vs budget',
	],
	'fpa-forecast': ['forecast dashboard', 'forecast outlook'],
	'fpa-statements': ['financial statements', 'three statement dashboard'],
	'fpa-scenarios': ['scenario planner', 'scenario planning', 'scenarios'],
	'fpa-budget-control': ['budget control dashboard'],
};

const normalize = (text: string) =>
	text
		.toLowerCase()
		.replace(/&/g, ' and ')
		.replace(/[^\p{L}\p{N}]+/gu, ' ')
		.trim();

function takePhrase(text: string, phrase: string): string | null {
	const padded = ' ' + text + ' ';
	const match = ' ' + normalize(phrase) + ' ';
	if (match === '  ' || !padded.includes(match)) return null;
	return padded.replace(match, ' ').trim();
}

function stripRequest(text: string): string {
	return normalize(text)
		.replace(
			/^(?:jarvis )?(?:please )?(?:can you |could you |i want to )?(?:show me |take me to |go to |show |open |display |switch to )/,
			'',
		)
		.replace(/\bplease$/, '')
		.trim();
}

const glue = /\b(the|dashboard|workspace|view|for|in|with|on|and|period|scope)\b/g;

export function resolveNavigation(
	request: string,
	catalog: Catalog,
	personal: PersonalDashboard[],
	location: URL,
	workspaces: Workspace[] = [],
): JarvisResult {
	const destinations: Destination[] = [
		...pages,
		...catalog.dashboards.map((dashboard) => ({
			dashboard,
			title: dashboard.title,
			href: '/dashboards/' + encodeURIComponent(dashboard.id),
			aliases: [...(dashboardAliases[dashboard.id] ?? []), dashboard.id],
		})),
		...workspaces.map(({ id, name }) => ({
			title: name,
			href: '/projects/' + encodeURIComponent(id),
			aliases: [name + ' workspace'],
		})),
		...personal.map(({ id, title }) => ({
			title,
			href: '/dashboards/mine/' + encodeURIComponent(id),
			aliases: [],
		})),
	];
	const text = stripRequest(request);
	const active = destinations.find(({ href }) => href === location.pathname);
	const matches = destinations.flatMap((destination) =>
		[destination.title, ...destination.aliases].flatMap((name) => {
			const rest = takePhrase(text, name);
			return rest === null ? [] : [{ destination, rest, length: normalize(name).length }];
		}),
	);
	const results = matches.map(({ destination, rest, length }) => ({
		result: applyScope(destination, rest, catalog, active, location, false),
		length,
	}));
	const successful = results.flatMap(({ result, length }) =>
		result.kind === 'open' ? [{ result, length }] : [],
	);
	const longest = Math.max(...successful.map(({ length }) => length));
	const best = new Map(
		successful
			.filter(({ length }) => length === longest)
			.map(({ result }) => [result.href, result]),
	);
	if (best.size === 1) return [...best.values()][0];
	if (best.size > 1) {
		return {
			kind: 'clarify',
			message:
				'That name matches more than one view. Try its full title or open it from All dashboards.',
		};
	}
	if (active?.dashboard) {
		const followUp = applyScope(active, text, catalog, active, location, true);
		if (followUp.kind === 'open') return followUp;
	}
	return (
		results.sort((a, b) => b.length - a.length)[0]?.result ?? {
			kind: 'clarify',
			message:
				'Try an available dashboard or page by name. You can take analysis questions to the Chief of Staff.',
		}
	);
}

function applyScope(
	destination: Destination,
	remainder: string,
	catalog: Catalog,
	active: Destination | undefined,
	location: URL,
	followUp: boolean,
): JarvisResult {
	const { dashboard, href, title } = destination;
	const params = new URLSearchParams();
	const scope: string[] = [];
	let rest = remainder;
	const sameScope = takePhrase(rest, 'same scope');
	if (sameScope !== null && active?.dashboard && dashboard) rest = sameScope;
	const keep = dashboard && (href === active?.href || (sameScope !== null && active?.dashboard));

	if (dashboard) {
		const filters = catalog.filters.filter(
			(filter) => dashboard.filter_ids?.includes(filter.id) ?? true,
		);
		const settings: { id: string; options: Option[] }[] = filters.map((filter) => ({
			id: filter.id,
			options: [{ value: 'all', label: filter.all_label }, ...filter.options],
		}));
		if (!dashboard.fixed_period) {
			const periods =
				dashboard.layout === 'cockpit'
					? catalog.periods
					: (dashboard.periods ?? catalog.periods);
			const monthAliases =
				dashboard.layout === 'cockpit' ? currentMonthNames(catalog.asof) : [];
			settings.push({
				id: 'period',
				options: periods.map((option) =>
					option.value === 'mom' ? { ...option, aliases: monthAliases } : option,
				),
			});
		}
		if (sameScope !== null && active?.dashboard) {
			const previousIds = ['period', ...catalog.filters.map(({ id }) => id)];
			const incompatible = previousIds.some((id) => {
				const value = location.searchParams.get(id);
				return (
					value &&
					value !== 'all' &&
					!settings
						.find((setting) => setting.id === id)
						?.options.some((option) => option.value === value)
				);
			});
			if (incompatible) {
				return {
					kind: 'clarify',
					message:
						'That view cannot use the current scope. Open it by name to use its default scope.',
				};
			}
		}
		let changed = false;
		for (const { id, options } of settings) {
			const matches = options
				.flatMap((option) => {
					const phrases = [option.label, option.value, ...(option.aliases ?? [])].sort(
						(a, b) => b.length - a.length,
					);
					for (const phrase of phrases) {
						// An unqualified "all" is ambiguous across several filters.
						if (phrase === 'all') continue;
						const remaining = takePhrase(rest, phrase);
						if (remaining !== null) return [{ option, remaining }];
					}
					return [];
				})
				.sort((a, b) => a.remaining.length - b.remaining.length);
			const picked = matches[0];
			if (picked && matches[1]?.remaining === picked.remaining) {
				return {
					kind: 'clarify',
					message: 'That filter value is ambiguous. Try its full label.',
				};
			}
			if (picked) {
				changed = true;
				rest = picked.remaining;
			}
			const current = keep
				? options.find(({ value }) => value === location.searchParams.get(id))
				: undefined;
			const option = picked?.option ?? current;
			if (option) {
				params.set(id, option.value);
				scope.push(option.label);
			}
		}
		if (followUp && !changed && sameScope === null) {
			return {
				kind: 'clarify',
				message: 'Choose a filter or period offered by this dashboard.',
			};
		}
	}
	if (rest.replace(glue, '').trim()) {
		return {
			kind: 'clarify',
			message:
				'I couldn’t match the full request. Try the view name with a period or filter shown on that dashboard.',
		};
	}
	const query = params.toString();
	return { kind: 'open', title, scope, href: query ? href + '?' + query : href };
}

function currentMonthNames(asof: string): string[] {
	const date = new Date(asof);
	if (!Number.isFinite(date.getTime())) return [];
	const month = new Intl.DateTimeFormat('en', { month: 'long', timeZone: 'UTC' }).format(date);
	return [month + ' ' + date.getUTCFullYear(), month];
}
