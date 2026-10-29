// Element-level gate: enable remark-math only when the source clearly contains math.
import { readFile } from "node:fs/promises"

const W = process.argv[2]
const imp = p => import(`${W}/${p}`)
const { unified } = await imp("unified/index.js")
const remarkParse = (await imp("remark-parse/index.js")).default
const { math } = await imp("micromark-extension-math/index.js")
const { mathFromMarkdown } = await imp("mdast-util-math/index.js")

function currentGate(source) {
  return /\$\$[\s\S]+?\$\$|\$(?!\s)[^$\n]+?(?<!\s)\$/.test(source)
}

// Code spans and fenced blocks never contain math, so their `$` must not count.
const CODE = /```[\s\S]*?(?:```|$)|~~~[\s\S]*?(?:~~~|$)|`[^`\n]+`/g
// Display: unescaped `$$` pair with non-blank content.
const DISPLAY = /(?<![\\$])\$\$(?=[\s\S]*?\S[\s\S]*?\$\$)[\s\S]+?(?<!\\)\$\$/
// Inline (Pandoc): unescaped `$`, non-space after it, non-space (and not a
// backslash) before the closing `$`, closing `$` not followed by a digit.
const INLINE = /(?<![\\$])\$(?![\s$])[^$\n]*?[^\s\\$]\$(?![\d$])/

function proposedGate(source) {
  const text = source.replace(CODE, "")
  return DISPLAY.test(text) || INLINE.test(text)
}

function render(src, gate) {
  const p = unified().use(remarkParse)
  if (gate(src)) {
    p.data("micromarkExtensions", [math()])
    p.data("fromMarkdownExtensions", [mathFromMarkdown()])
  }
  const root = p.runSync(p.parse(src))
  const out = []
  ;(function walk(n) {
    if (n.type === "inlineMath") out.push(`⟦${n.value}⟧`)
    else if (n.type === "math") out.push(`⟦⟦${n.value}⟧⟧`)
    else if (n.type === "text") out.push(n.value)
    else if (n.type === "inlineCode") out.push("`" + n.value + "`")
    else if (n.type === "code") out.push("```" + n.value + "```")
    else n.children?.forEach(walk)
  })(root)
  return out.join("")
}

const cases = JSON.parse(await readFile(process.argv[3], "utf8"))
for (const [group, list] of Object.entries(cases)) {
  console.log(`\n## ${group}`)
  for (const s of list) {
    const a = render(s, currentGate)
    const b = render(s, proposedGate)
    console.log(
      `${a === b ? "  same" : "  DIFF"} | ${JSON.stringify(s)}\n         now:  ${JSON.stringify(a)}\n         new:  ${JSON.stringify(b)}`
    )
  }
}
