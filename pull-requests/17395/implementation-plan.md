# P4.2 — prefer-nullish-coalescing (markdown, theme, icons)

Wave 4. ESLint only (`@typescript-eslint/prefer-nullish-coalescing`). Type-aware, so oxlint does not own this rule. Do not enable it in `.oxlintrc.json`.

## Slice

Enable the rule (already `"error"` for `components/widgets/**`) for:

- `components/shared/StreamlitMarkdown/**`
- `components/shared/Icon/**`
- `theme/utils.ts` and `theme/utils.test.ts`
- `DeckGlJsonChart/utils/colors.ts` and `colors.test.ts`

Live count after enabling: **49** errors (wiki upper bound for StreamlitMarkdown was 19; that file still has 19).

## Stay off

Do not enable `no-unnecessary-condition`, `strict-boolean-expressions`, or the rest of the frontend (P4.3). Do not turn on Wave 6 Testing Library rules.

## Enable, then clean

| Site | Action |
| --- | --- |
| Remark `node.data` / `hProperties` | `??=` (object or nullish only; same as `\|\|`) |
| `className`, language capture, icon size/margin/padding/testid | `??` (empty string is not a distinct sentinel, or the fallback equals `""`) |
| `baseThemeConfig`, `variantSection`, heading font-size array | `??` (objects and arrays are truthy) |
| Deck.gl color channels | `??` so channel `0` and alpha `0` are kept; missing alpha still defaults to 255 |
| Parsed-color fallback `\|\| selectedColor` | `??` (return is an array or `null`) |
| Optional booleans (`isLabel`, `hideAnchor`, inherit flags) | keep `\|\|` — `false` and unset both mean off |
| Blank anchor, help text, link `target`/`rel` | keep `\|\|` — `""` means unset; blank target/rel must stay `_blank` / `noopener` |
| Sidebar `backgroundColor` / `secondaryBackgroundColor` | keep `\|\|` — protobuf `""` means unset |
| Icon `color` | keep `\|\|` — blank color is unset (`undefined` or `inherit`) |

Disables use `eslint-disable-next-line <rule> -- reason`. No unattended `--fix`.

## Tests

- `colors.test.ts`: explicit alpha `0` stays transparent when unselected and is boosted when selected
- `utils.test.ts`: blank sidebar background colors fall back to the main theme
- `StreamlitMarkdown.test.tsx`: blank anchor is generated from text; `hideAnchor={false}` still hides the anchor in the sidebar; blank link target/rel keep the safe defaults
- `DynamicIcon.test.tsx`: blank material icon color is `inherit`

## Verify

```bash
cd frontend && yarn exec eslint --no-cache lib/src/components/shared/StreamlitMarkdown lib/src/components/shared/Icon lib/src/theme/utils.ts lib/src/theme/utils.test.ts lib/src/components/elements/DeckGlJsonChart/utils/colors.ts lib/src/components/elements/DeckGlJsonChart/utils/colors.test.ts
cd frontend && yarn test lib/src/components/shared/StreamlitMarkdown/StreamlitMarkdown.test.tsx lib/src/components/shared/Icon/DynamicIcon.test.tsx lib/src/theme/utils.test.ts lib/src/components/elements/DeckGlJsonChart/utils/colors.test.ts
make frontend-lint
```

Est. LOC: well under 800. No follow-up row.
