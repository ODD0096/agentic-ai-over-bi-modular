/**
 * A person's name for labels, never their e-mail (UI/UX audit H2). The same rule as the backend's
 * `tenancy.display_name`: the stored name when it is one; when it is empty or is itself an e-mail address, the
 * e-mail's local part as words (`daan.kuipers@x.example` → `Daan Kuipers`).
 */
export const personName = (
	name: string | null | undefined,
	email: string | null | undefined,
): string => {
	const n = (name ?? '').trim();
	if (n && !n.includes('@')) return n;
	const local = (email || n).split('@', 1)[0] ?? '';
	const words = local
		.replace(/[_-]/g, '.')
		.split('.')
		.filter(Boolean)
		.map((w) => w.charAt(0).toUpperCase() + w.slice(1));
	return words.join(' ') || n || (email ?? '');
};
