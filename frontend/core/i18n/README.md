# core/i18n

Localisation with `next-intl`. No locale in URLs: the language is the `ecl_lang` cookie (the preferences store writes it), read per request.

## Structure

- `config.ts`: supported languages, default, cookie name.
- `request.ts`: per-request config (reads the cookie, loads the messages); registered in `next.config.ts`.
- `messages.ts`: the list of namespaces and the loader.
- `messages/{en,ar}/<namespace>.json`: the text, one file per namespace and language.
- `global.d.ts`: types the keys so `t('missing.key')` fails `tsc`.
- `messages.test.ts`: English and Arabic must have the same keys.

## Rules

- No user-facing string literal in TSX: use `useTranslations('<namespace>')`.
- English text stays identical to the pre-refactor text (the Playwright flows click by it).
- Add a key to both languages in the same change; the parity test fails otherwise.

## How to add a namespace

1. Create `messages/en/<ns>.json` and `messages/ar/<ns>.json`.
2. Add `<ns>` to `NAMESPACES` in `messages.ts`.
3. Add its English file to `test/messages.ts` so component tests render real text.
