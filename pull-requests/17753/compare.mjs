// Compare current remark-math inline parsing with a Pandoc-style rule.
import { readFile } from "node:fs/promises"

const W = process.argv[2]
const imp = p => import(`${W}/${p}`)
const { unified } = await imp("unified/index.js")
const remarkParse = (await imp("remark-parse/index.js")).default
const { math } = await imp("micromark-extension-math/index.js")
const { mathFromMarkdown } = await imp("mdast-util-math/index.js")
const { mathFlow } = await imp("micromark-extension-math/lib/math-flow.js")
const { markdownLineEnding, asciiDigit } = await imp(
  "micromark-util-character/index.js"
)

const DOLLAR = 36
const SPACE = 32
const isBlank = c => c === null || c === SPACE || markdownLineEnding(c)

// Copy of micromark-extension-math's mathText with Pandoc's single-dollar rule:
// opening `$` must be followed by non-space; closing `$` must be preceded by
// non-space and not followed by a digit. `$$...$$` keeps the original behavior.
function pandocMathText() {
  const original = math().text[DOLLAR]
  return {
    name: "mathText",
    tokenize,
    resolve: original.resolve,
    previous: original.previous,
  }
  function tokenize(effects, ok, nok) {
    let sizeOpen = 0
    let size
    let token
    let prev
    return start
    function start(code) {
      effects.enter("mathText")
      effects.enter("mathTextSequence")
      return sequenceOpen(code)
    }
    function sequenceOpen(code) {
      if (code === DOLLAR) {
        effects.consume(code)
        sizeOpen++
        return sequenceOpen
      }
      if (sizeOpen === 1 && isBlank(code)) return nok(code)
      effects.exit("mathTextSequence")
      return between(code)
    }
    function between(code) {
      if (code === null) return nok(code)
      if (code === DOLLAR) {
        token = effects.enter("mathTextSequence")
        size = 0
        return sequenceClose(code)
      }
      if (code === SPACE) {
        effects.enter("space")
        effects.consume(code)
        effects.exit("space")
        prev = code
        return between
      }
      if (markdownLineEnding(code)) {
        effects.enter("lineEnding")
        effects.consume(code)
        effects.exit("lineEnding")
        prev = code
        return between
      }
      effects.enter("mathTextData")
      return data(code)
    }
    function data(code) {
      if (code === null || code === SPACE || code === DOLLAR || markdownLineEnding(code)) {
        effects.exit("mathTextData")
        return between(code)
      }
      effects.consume(code)
      prev = code
      return data
    }
    function sequenceClose(code) {
      if (code === DOLLAR) {
        effects.consume(code)
        size++
        return sequenceClose
      }
      const pandocReject =
        sizeOpen === 1 && (isBlank(prev) || asciiDigit(code))
      if (size === sizeOpen && !pandocReject) {
        effects.exit("mathTextSequence")
        effects.exit("mathText")
        return ok(code)
      }
      token.type = "mathTextData"
      prev = DOLLAR
      return data(code)
    }
  }
}

const currentExt = math()
const pandocExt = {
  flow: { [DOLLAR]: mathFlow },
  text: { [DOLLAR]: pandocMathText() },
}

function render(src, ext) {
  const p = unified().use(remarkParse)
  p.data("micromarkExtensions", [ext])
  p.data("fromMarkdownExtensions", [mathFromMarkdown()])
  const root = p.runSync(p.parse(src))
  const out = []
  ;(function walk(n) {
    if (n.type === "inlineMath") out.push(`⟦${n.value}⟧`)
    else if (n.type === "math") out.push(`⟦⟦${n.value}⟧⟧`)
    else if (n.type === "text") out.push(n.value)
    else if (n.type === "inlineCode") out.push("`" + n.value + "`")
    else n.children?.forEach(walk)
  })(root)
  return out.join("")
}

const cases = JSON.parse(await readFile(process.argv[3], "utf8"))
for (const [group, list] of Object.entries(cases)) {
  console.log(`\n## ${group}`)
  for (const s of list) {
    const a = render(s, currentExt)
    const b = render(s, pandocExt)
    console.log(
      `${a === b ? "  same" : "  DIFF"} | ${JSON.stringify(s)}\n         now:    ${JSON.stringify(a)}\n         pandoc: ${JSON.stringify(b)}`
    )
  }
}
