// Quick sign-in for local demos: the login page lists the demo accounts configured in .env and signs in with the one
// chosen, so nobody has to type them. The passwords stay on the server — the browser sends only which account.
// Off by default (review of 11 Nov 2026, S10; roadmap spec 0.5): it works only with QUICK_LOGIN=1, and on a
// production build (NODE_ENV=production) only when QUICK_LOGIN_PRODUCTION_BUILD=1 says so as well, which the local
// Docker demo needs because it runs a production build. The Host header is not consulted: the client controls it.
// Disabled, both routes answer 404.
import { withPublic } from '@/auth/with-auth';
import { auth } from '@/auth/auth';
import { quickLoginEnabled } from '@lib/quickLogin';

export const dynamic = 'force-dynamic';

type Account = { key: string; company: string; role: string; prefix?: string; email?: string };

/** Accounts offered: by their prefix in .env (<PREFIX>_EMAIL and <PREFIX>_PASSWORD), or the Budgeting & FP&A demo
    people of the fictional Cedarline and Qarnet groups (their e-mail here, the one shared FPA_DEMO_PASSWORD in .env). */
const ACCOUNTS: Account[] = [
	{
		key: 'admin',
		prefix: 'AUTO_ONTOLOGY_ADMIN',
		company: 'Sahra Gulf Bank (fictional)',
		role: 'Administrator',
	},
	{
		key: 'sahra_validator',
		prefix: 'SAHRA_VALIDATOR',
		company: 'Sahra Gulf Bank (fictional)',
		role: 'Rania Aziz · model validator',
	},
	{
		key: 'sahra_approver',
		prefix: 'SAHRA_APPROVER',
		company: 'Sahra Gulf Bank (fictional)',
		role: 'Faisal Al Rashid · approver',
	},
	{
		key: 'azirra',
		prefix: 'AZIRRA_DEMO_ADMIN',
		company: 'Azirra Basin Energy (synthetic)',
		role: 'Administrator · model developer',
	},
	{
		key: 'azirra_owner',
		prefix: 'AZIRRA_OWNER',
		company: 'Azirra Basin Energy (synthetic)',
		role: 'Leena Haddad · business owner',
	},
	{
		key: 'azirra_validator',
		prefix: 'AZIRRA_VALIDATOR',
		company: 'Azirra Basin Energy (synthetic)',
		role: 'Maya Fares · model validator',
	},
	{
		key: 'azirra_approver',
		prefix: 'AZIRRA_APPROVER',
		company: 'Azirra Basin Energy (synthetic)',
		role: 'Hala Nasser · approver',
	},
	...(
		[
			[
				'cdl_admin',
				'it.admin@cedarline.example',
				'Cedarline Group (fictional)',
				'IT administrator',
			],
			[
				'cdl_head',
				'daan.kuipers@cedarline.example',
				'Cedarline Group (fictional)',
				'Daan Kuipers · Head of FP&A',
			],
			[
				'cdl_analyst',
				'mei.tan@cedarline.example',
				'Cedarline Group (fictional)',
				'Mei Tan · FP&A analyst',
			],
			[
				'cdl_controller',
				'tom.bakker@cedarline.example',
				'Cedarline Group (fictional)',
				'Tom Bakker · controller',
			],
			[
				'cdl_owner',
				'jonas.peeters@cedarline.example',
				'Cedarline Group (fictional)',
				'Jonas Peeters · budget owner Retail',
			],
			[
				'cdl_hr',
				'lina.haddad@cedarline.example',
				'Cedarline Group (fictional)',
				'Lina Haddad · HR',
			],
			[
				'cdl_project',
				'ruben.dewit@cedarline.example',
				'Cedarline Group (fictional)',
				'Ruben de Wit · project owner',
			],
			[
				'qrn_admin',
				'it.admin@qarnet.example',
				'Qarnet Energy Group (fictional)',
				'IT administrator',
			],
			[
				'qrn_head',
				'hessa.almansoori@qarnet.example',
				'Qarnet Energy Group (fictional)',
				'Hessa Al Mansoori · Head of FP&A',
			],
			[
				'qrn_cfo',
				'khalid.alsuwaidi@qarnet.example',
				'Qarnet Energy Group (fictional)',
				'Khalid Al Suwaidi · CFO',
			],
			[
				'qrn_analyst',
				'priya.raman@qarnet.example',
				'Qarnet Energy Group (fictional)',
				'Priya Raman · FP&A analyst',
			],
			[
				'qrn_controller',
				'omar.farouk@qarnet.example',
				'Qarnet Energy Group (fictional)',
				'Omar Farouk · controller',
			],
			[
				'qrn_owner_ref',
				'rashid.alnuaimi@qarnet.example',
				'Qarnet Energy Group (fictional)',
				'Rashid Al Nuaimi · budget owner Refining',
			],
			[
				'qrn_owner_mid',
				'mariam.alhashemi@qarnet.example',
				'Qarnet Energy Group (fictional)',
				'Mariam Al Hashemi · budget owner Midstream & Gas',
			],
			[
				'qrn_owner_mkt',
				'layla.mahmoud@qarnet.example',
				'Qarnet Energy Group (fictional)',
				'Layla Mahmoud · budget owner Marketing & Trading',
			],
			[
				'qrn_owner_ups',
				'saeed.alketbi@qarnet.example',
				'Qarnet Energy Group (fictional)',
				'Saeed Al Ketbi · budget owner Upstream',
			],
			[
				'neg_admin',
				'it.admin@nerava.example',
				'Nerava Energy Group (fictional)',
				'IT administrator',
			],
			[
				'neg_cfo',
				'cfo@nerava.example',
				'Nerava Energy Group (fictional)',
				'Selim Darvani · CFO',
			],
			[
				'neg_fpa_mgr',
				'fpa.manager@nerava.example',
				'Nerava Energy Group (fictional)',
				'Leyla Orhan · FP&A Manager',
			],
			[
				'neg_analyst',
				'fpa.analyst@nerava.example',
				'Nerava Energy Group (fictional)',
				'Tomas Veld · FP&A Analyst',
			],
			[
				'neg_controller',
				'controller@nerava.example',
				'Nerava Energy Group (fictional)',
				'Ines Marlow · Financial Controller',
			],
			[
				'neg_budget_owner',
				'budget.owner@nerava.example',
				'Nerava Energy Group (fictional)',
				'Rafiq Senner · Budget Owner',
			],
			[
				'neg_bu_head',
				'bu.head@nerava.example',
				'Nerava Energy Group (fictional)',
				'Mira Castell · BU Head Upstream',
			],
			[
				'neg_platform',
				'platform.admin@nerava.example',
				'Nerava Energy Group (fictional)',
				'Odile Brant · Platform Administrator',
			],
			[
				'neg_audit',
				'internal.audit@nerava.example',
				'Nerava Energy Group (fictional)',
				'Hamid Corva · Internal Audit',
			],
			[
				'cvn_admin',
				'platform.admin@corvane.example',
				'Corvane Energy Group (fictional)',
				'Jonas Ekdahl · Platform Administrator',
			],
			[
				'cvn_cfo',
				'cfo@corvane.example',
				'Corvane Energy Group (fictional)',
				'Adrian Vossberg · CFO',
			],
			[
				'cvn_fpa_mgr',
				'fpa.manager@corvane.example',
				'Corvane Energy Group (fictional)',
				'Noor Haldane · FP&A Manager',
			],
			[
				'cvn_analyst',
				'fpa.analyst@corvane.example',
				'Corvane Energy Group (fictional)',
				'Tarik Lemaire · FP&A Analyst',
			],
			[
				'cvn_controller',
				'controller@corvane.example',
				'Corvane Energy Group (fictional)',
				'Sanne Okafor · Financial Controller',
			],
			[
				'cvn_budget_owner',
				'budget.owner@corvane.example',
				'Corvane Energy Group (fictional)',
				'Rui Castellan · Budget Owner',
			],
			[
				'cvn_bu_head',
				'bu.head@corvane.example',
				'Corvane Energy Group (fictional)',
				'Dalia Ferreira · BU Head Upstream',
			],
			[
				'cvn_audit',
				'internal.audit@corvane.example',
				'Corvane Energy Group (fictional)',
				'Ilse Varga · Internal Audit',
			],
		] as const
	).map(([key, email, company, role]) => ({ key, email, company, role })),
];

const emailOf = (a: Account) => (a.prefix ? process.env[`${a.prefix}_EMAIL`] : a.email);
const passwordOf = (a: Account) =>
	a.prefix ? process.env[`${a.prefix}_PASSWORD`] : process.env.FPA_DEMO_PASSWORD;

function available() {
	if (!quickLoginEnabled()) return [];
	return ACCOUNTS.filter((a) => emailOf(a) && passwordOf(a));
}

const notAvailable = () =>
	Response.json({ error: 'Quick sign-in is not available here', accounts: [] }, { status: 404 });

export const GET = withPublic(async () =>
	!quickLoginEnabled()
		? notAvailable()
		: Response.json({
				accounts: available().map((a) => ({
					key: a.key,
					company: a.company,
					role: a.role,
					label: `${a.company} · ${a.role}`,
					email: emailOf(a),
				})),
			}),
);

export const POST = withPublic(async (req: Request) => {
	const { key } = (await req.json().catch(() => ({}))) as { key?: string };
	const account = available().find((a) => a.key === key);
	if (!account) return notAvailable();
	// sign in on the server: Better Auth answers with the session cookie, which goes straight back to the browser
	return auth.api.signInEmail({
		body: {
			email: emailOf(account)!,
			password: passwordOf(account)!,
		},
		headers: req.headers,
		asResponse: true,
	});
});
