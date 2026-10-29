# Dollar amounts parsed as LaTeX: approaches compared

Problem: `st.caption("$315K of $1.46M quota")` rendered `315K of ` as inline math.
`micromark-extension-math` 3.1.0 (via `remark-math` 6) pairs any `$` with the next
`$`, like a code span. Its only option is `singleDollarTextMath` (on/off). Before
this PR, remark-math ran on every Markdown source, and `containsMathSyntax` only
decided whether to lazy-load KaTeX. So undetected pairs showed up as inline-code
chips.

## Approach A: Pandoc rule inside the parser (not chosen)

A patched copy of the mathText tokenizer (`compare.mjs`) where the opening `$` must
be followed by a non-space, and the closing `$` must be preceded by a non-space and
not followed by a digit.

- Fixes `$5 and $10`, `$5-$10`, `$5/$10`, `US$5 and US$10`, `5$ and 10$`.
- Needs a forked micromark construct (no upstream option).
- Breaks matplotlib-style `1.5$\times$10$^6$`: math becomes `\times$10`.

## Approach B: element-level gate (chosen)

`gate.mjs` runs `containsMathSyntax` with the Pandoc rule, ignoring code and `\$`,
and only enables remark-math + KaTeX when it finds a formula. Otherwise the parser
is unchanged.

| Input | Before | After |
|---|---|---|
| `$315K of $1.46M quota`, `$5 and $10`, `$5-$10`, `$5/$10`, `US$5 and US$10` | math / code chip | text |
| `` `echo $HOME/$USER` `` + `$5 and $10` in one element | math | text |
| `$E=mc^2$`, `$n$-th`, `1.5$\times$10$^6$`, `$$` blocks, `st.latex` | math | math |
| Mixed: `Costs $5 and $10 where $x$ is the rate` | broken | broken (same as before; needs `\$`) |
| Only formula padded / followed by a digit / multi-line | chip / math / chip | text |
| `$AAPL/$TSLA`, `$HOME/$USER` | math | math |

Streaming: the check runs on the remend-processed source (so an unfinished `$$`
block renders as math) and ignores a closing `$` at the very end of the source, so
`$5-$` at a chunk boundary doesn't flip the element to math.

Run: `node compare.mjs <frontend/node_modules> cases.json` and
`node gate.mjs <frontend/node_modules> gate-cases.json`. The regexes in `gate.mjs`
are an earlier draft; the PR has the final ones.
