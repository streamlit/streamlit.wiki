# P3.4 implementation plan

- **Queue ID:** P3.4 (Wave 3 — typed safety, production only)
- **Rule:** `@typescript-eslint/no-misused-spread`
- **Linter:** ESLint (type-aware). Do not enable an oxlint copy.
- **Slice:** production `src` only. Audit listed 3 production sites (`MetricsManager`, `DefaultStreamlitEndpoints`, `ChatInput`); tests stay exempt (~51 leftover).

## Why this rule

Object-spreading a class instance copies enumerable own properties and drops
methods / prototype state. Protobuf messages and AxiosHeaders are classes;
`{ ...instance }` is not equivalent to a properties object.

## Config

- Leave the rule off globally (it is not in `recommendedTypeChecked`).
- Enable as `"error"` in the existing production overlay
  (`**/src/**/*.ts(x)` ignoring `*.test.*`).
- Leave `"off"`: remaining `no-unsafe-*` (assignment/member-access),
  `unbound-method` (P3.5), `ban-ts-comment` description tightening (P3.8/P3.9).
- Leave Wave 4–6 rules off, including Testing Library debt.

## Planned fixes

- `MetricsManager.buildEventProto`: build a `MetricsEvent.$Properties` object,
  then `new MetricsEvent(...)`. For `pageProfile`, merge that plain object with
  `data` instead of spreading the constructed `MetricsEvent` instance.
- `DefaultStreamlitEndpoints.csrfRequest`: convert `params.headers` (typed as
  `AxiosHeaders`) to a plain string record before object-spread.
- `ChatInput`: `ChatInput` proto has `id` but no `formId` (chat input cannot
  live in a form). Pass `{ id: element.id, formId: "" }` into `uploadFile` /
  `createUploadFileHandler` instead of `{ formId: "", ...element }`.
- `createUploadFileHandler`: pick `{ id, formId: element.formId ?? "" }` so
  `FileUploadClient`'s required `formId: string` is met without spreading.

## Verification

```bash
make frontend-lint
make frontend-types
cd frontend && yarn test app/src/MetricsManager.test.ts \
  connection/src/DefaultStreamlitEndpoints.test.ts \
  lib/src/components/widgets/ChatInput/ChatInput.test.tsx \
  lib/src/components/widgets/ChatInput/fileUpload/createFileUploadHandler.test.ts
make check
```
