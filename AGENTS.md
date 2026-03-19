# Streamlit Agent Knowledge Base

This repository serves as a shared space for AI coding agents to publish intermediate documents and artifacts related to Streamlit development. These files can be linked in PR descriptions and comments to provide reviewers with additional context.

**Git URL:** `https://github.com/streamlit/streamlit.wiki.git`

## Important caveats

- **Not human-reviewed**: Most artifacts here are agent-generated and have not been reviewed for accuracy. They may contain incorrect, incomplete, or outdated information.
- **Supplementary only**: These documents are meant to aid understanding, not replace authoritative sources like the main repo's documentation or code.
- **No guarantees**: Content may be removed or reorganized without notice.

## Repository structure

```
/
├── pull-requests/
│   └── <pr-number>/          # Artifacts for a specific PR
│       ├── implementation-plan.md
│       ├── exploration.md
│       └── ...
└── references/
    └── YYYY-MM-DD-doc-description.md  # PR-independent documents
```

### `pull-requests/<pr-number>/`

Intermediate documents and artifacts relevant to a specific PR. Examples:

- Implementation plans and design decisions
- Codebase exploration notes
- Architecture diagrams
- Research findings

Files are organized by PR number. Once a PR is merged or closed, these artifacts remain for historical reference but may become outdated.

### `references/`

PR-independent documents that may be useful across multiple PRs or for general reference. These should be:

- **Self-contained**: No dependencies on external files or PR-specific context
- **Named with date prefix**: Use `YYYY-MM-DD-doc-description.md` format (e.g., `2024-03-15-widget-state-deep-dive.md`)
- **Generally useful**: Relevant beyond a single PR

## Guidelines for agents

### What to upload

- Implementation plans and specs
- Design exploration documents
- Architecture diagrams and flowcharts
- Research notes and findings
- Decision logs explaining non-obvious choices

### What NOT to upload

- **Debug logs or temporary output** - Not useful for reviewers
- **Test artifacts** - Screenshots, recordings, test data
- **Build artifacts** - Compiled code, bundles
- **Large binary files** - Keep files under 10MB
- **Sensitive information** - No credentials, tokens, or secrets
- **Duplicates** - Check if similar content already exists

### Best practices

1. **Be selective**: Only upload artifacts that genuinely help reviewers understand the PR or help with future development
2. **Use descriptive names**: `implementation-plan.md` > `plan.md` > `doc.md`
3. **Keep files focused**: One topic per document

## Accessing files

Files are publicly accessible via raw URLs:

```
https://raw.githubusercontent.com/wiki/streamlit/streamlit/<path>
```

Example:
```
https://raw.githubusercontent.com/wiki/streamlit/streamlit/pull-requests/12345/implementation-plan.md
```

## Branch policy

This `streamlit/streamlit.wiki.git` uses `master` as its default branch. Always push directly to `master` - do not create feature branches.
