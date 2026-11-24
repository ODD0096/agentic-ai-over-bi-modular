# features/tags

The Tags area of Settings: the list of tags (search, create, rename, delete) and the page of one tag with everything it labels. It is the reference for how a feature is organised.

## Structure

```text
features/tags/
  index.ts                  what the rest of the app may import: TagsScreen, TagsScreenSkeleton, TAGS_PATH, tagPath
  paths.ts                  the URLs of this feature (kept apart so the list and the detail never import each other)
  components/<Name>/        one folder per component: Name.tsx, index.ts, Name.test.tsx
    TagsScreen              the list, or one tag named by ?focus=
    TagsList, TagsTable     the list and its table
    TagNameDialog, DeleteTagDialog
    TagDetail, TaggedItemsTable, TaggedByCell, TagAuthorCell
  hooks/                    the logic, with no markup
    useTagsList             paged list, server-side search
    useTagActions           create, rename, delete and the two dialogs
    useTagDetail            the tag and the objects it labels
  utils/tagItemPath.ts      where a tagged object's own page lives
```

The route file `app/settings/tags/page.tsx` only renders `TagsScreen` inside the `Suspense` that `useSearchParams` needs.

## Rules

- A component renders and wires; the logic is in a hook; the network is in `@core/services/tags`. No component calls `fetch`.
- Every string is a message in `core/i18n/messages/<locale>/tags.json` (English and Arabic), read with `useTranslations('tags')`. No literal in TSX.
- Controls that change data sit under `<Can do={{ [Resource.Tag]: [Action.Manage] }}>` / `useCan`; the server still enforces the permission.
- Other features import this one only through `index.ts` (or `paths.ts` for a URL), never its internals.
- The look is unchanged: the classes are the ones the screen always had, taking their values from the existing design tokens.

## Why

A new person can find any behaviour in one place: a column in `TagsTable`, a rule about names in `useTagActions`, a sentence in `tags.json`. A change to wording or to the backend touches one file.

## How to add

A new column: add its message to both `tags.json` files and its entry in `TagsTable`. A new action: a mutation in `core/services/tags`, a method in `useTagActions`, a menu item in `TagsTable`, and its messages.
