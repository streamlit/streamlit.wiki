# Replace GitPython safely: QA report

## Result

The implementation meets the scoped requirements with no planned behavior
divergences.

## Review findings

- Fixed during QA: repository roots ending in a newline were decoded with
  `rstrip`, which removed part of the valid path. The decoder now removes only
  Git's output record terminator, with real-repository regression coverage.
- Accepted residual limitation: upstream names are split at the first `/`, so
  a remote name that itself contains `/` is not resolved. The GitPython
  implementation had the same behavior; changing it is outside this
  behavior-preserving dependency swap.

## Platform assessment

- The subprocess boundary uses argv-form execution, no shell, disabled stdin,
  prompts, pagers, and optional locks, plus a finite timeout.
- Path output is NUL-delimited and decoded defensively.
- Tests cover macOS/POSIX behavior directly and Windows-specific Git version
  output and path constraints. Linux and Windows execution remains CI
  coverage, since local QA ran on macOS.

## External test assessment

No external-hosted test is needed. The change affects only local, read-only Git
metadata collection for the deploy dialog and Python package dependencies; it
does not change routing, authentication, WebSockets, embedding, assets, CORS,
or security headers.
