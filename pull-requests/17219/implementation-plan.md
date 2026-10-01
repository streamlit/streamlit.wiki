# P3.1 implementation plan

- **Queue ID:** P3.1 (Wave 3 — typed safety, production only)
- **Rule:** `@typescript-eslint/use-unknown-in-catch-callback-variable`
- **Linter:** ESLint (type-aware). Do not enable an oxlint copy.
- **Slice:** ~15 src Promise `.catch` / `.then` rejection callbacks. Wiki: all src.

## Why this rule

Promise rejection callbacks default the error parameter to `any`, which
feeds `no-unsafe-*` (P3.2+). `try/catch` already uses `unknown` via
`strict` / `useUnknownInCatchVariables`. This rule closes the Promise
gap.

## Config

- Enable `"@typescript-eslint/use-unknown-in-catch-callback-variable": "error"` in `frontend/eslint.config.mjs`.
- Enable globally (0 test findings expected). Do not add a test overlay.
- Leave Wave 3 `no-unsafe-*` / `unbound-method` and Wave 4–6 rules off.
- Leave Wave 6 Testing Library debt off.

## Enable-then-clean

1. Add the rule.
2. Type each rejection param as `unknown`.
3. Narrow before property access. Do not blind-`--fix`.
   - Upload status strings: `ensureError(err).toString()` (existing helper).
   - `fetchFileURLs` string rejects: `ensureError(error).message` so
     `mockRejectedValue("Upload URLs failed")` still displays that string.
   - `DoInitPings`: value-import `FetchError` and `instanceof` narrow.
4. Intentional disables: none.

## Known sites (pre-count)

- Upload abort/error: `FileUploader.tsx`, `createFileUploadHandler.ts`, `CameraInput.tsx`
- `fetchFileURLs` string reject: `FileUploader.tsx`, `createDropHandler.ts`
- `DoInitPings.tsx`: `.catch((error: FetchError)` → `unknown` + `instanceof FetchError`
- Log-only: `ChatInput.tsx`, `useHandleJsContent.ts`, `App.tsx`, `CameraInput.tsx`
- Template interpolate: `withScreencast.tsx`, `WebsocketConnection.tsx`
- Already-narrowed: `useWaveformController.ts`

Preserve:
- String reject messages (`mockRejectedValue("Upload URLs failed")`)
- `err.toString()` for `Error` upload failures (not `ensureError().toString()`, which would prefix `Error: ` on string rejects)

## Verification

```bash
make frontend-lint
cd frontend && yarn test <touched test files>
```

No E2E. No `verbatimModuleSyntax`. No later-wave rules.
