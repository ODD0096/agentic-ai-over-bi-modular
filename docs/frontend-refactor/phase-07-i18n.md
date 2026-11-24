# Phase 7 — Localisation provider

**Progress (24 Nov 2026):** `core/i18n` (next-intl, cookie `ecl_lang`, namespaces `common` and `tags`, en+ar parity test) is in place and used by the tags slice. Other namespaces arrive with their slices; `ArabicLayer` is retired once a screen is fully catalogued.

**Goal:** every interface string comes from a typed catalogue; English and Arabic are first-class; numbers, dates and
money are formatted in one place; no magic strings.

## Today
- No catalogue. Strings are literals in TSX.
- `components/i18n/ArabicLayer.tsx` — in Arabic mode it walks the DOM, turns figures into placeholders, looks each
  English text up in a stored dictionary, asks the server (`app/api/i18n/[...path]`, Claude with an IFRS 9 glossary)
  for unknown ones and stores them; content marked `data-no-translate` is skipped. It hides the page briefly on first
  paint to avoid an English flash.
- `components/i18n/CurrencyLayer.tsx` — display currency conversion; `lib/money.ts`; `lib/i18n/lang.ts` (`uiLang`,
  `hasArabic`, 16 users).
- The language is a cookie; `<html lang dir>` set by the server.

## Library

Use **`next-intl`** (App Router native: works in server components with `getTranslations`, client with
`useTranslations`, ICU plurals/selects, typed keys from the `en` catalogue, `Intl` formatters). Check its Next 16
compatibility in its docs first; if it lags, implement the same API on `Intl` + a small provider (the call sites are
the same either way). **Do not use locale-prefixed routes** (`/ar/...`): keep the cookie, so URLs and the `proxy.ts`
public path list are unchanged.

## Deliverables — `frontend/core/i18n/`

| File | Contents |
| --- | --- |
| `config.ts` | `locales = ['en','ar'] as const`, default `en`, cookie name (the existing one), `dir(locale)` |
| `request.ts` | server: read cookie → locale → load messages (per-request) |
| `I18nProvider.tsx` | client provider in `app/layout.tsx` with only the namespaces the page needs |
| `messages/en/<namespace>.json`, `messages/ar/<namespace>.json` | one namespace per feature (`common`, `nav`, `dashboard`, `chat`, `admin`, `fpa`, …) — `common` holds shared verbs/labels |
| `format.ts` | `useFormat()` / `getFormat()`: `number`, `percent`, `money` (display currency from the preferences store — absorbs `CurrencyLayer` and `lib/money.ts`), `date`, `relativeTime`, Arabic digits when locale is `ar` |
| `types.d.ts` | key typing from `en` messages, so a missing key fails `tsc` |
| `check-messages.ts` | CI: every `en` key exists in `ar`, no unused keys, ICU syntax valid |
| `README.md` | how to add a string, naming (`feature.screen.element`), no concatenation, plurals via ICU |

## Migrating strings
- Seed `ar` messages from the ArabicLayer's stored dictionary (export it from where `app/api/i18n` stores it) so the
  Arabic wording users already see is preserved.
- Extract per feature in Phase 8 (each slice: its namespace, its literals → `t('…')`). Add the ESLint rule
  `react/jsx-no-literals` (or `eslint-plugin-i18next` `no-literal-string`) as a warning now, error in Phase 10, with an
  allow-list for symbols (`✦`, `·`, `→`).
- Strings that are not UI (error codes, enum values, query keys, CSS classes) are not translated and are not magic:
  they become typed constants/enums next to their owner.
- **ArabicLayer:** once a slice is fully on `t()`, mark its root `data-no-translate`; when all slices are done, remove
  the DOM walker. Keep the server translation endpoint for **dynamic content only** if the product still needs it
  (agent-authored text) — that is a product decision; record it in `README.md`. Remove the first-paint hide.
- RTL: `dir` on `<html>` from the server; module CSS uses logical properties (`margin-inline-start`,
  `padding-inline`, `inset-inline-end`); Tailwind uses `ms-*/me-*/ps-*/pe-*`, `start-*/end-*`. Charts keep
  left-to-right geometry (existing Arabic rule in `globals.css` moves to the chart module).

## Acceptance (infrastructure phase)
- [ ] Provider, formatters, catalogues for `common` and `nav`, type-checked keys, CI message check.
- [ ] Nav rail, top bar, user menu, language toggle fully on `t()` and `format` — the smoke suite passes in `en` and `ar`, and a test asserts the same keys exist in both catalogues.
- [ ] `lib/i18n/lang.ts` users switched to `useLocale()`; file deleted.
