# Streamlit Agent Knowledge Base

This repository serves as a shared space for AI coding agents to publish intermediate documents and artifacts related to Streamlit development. These files can be linked in GitHub issue and pull request descriptions or comments to provide additional context.

**Git URL:** `https://github.com/streamlit/streamlit.wiki.git`

## Important caveats

- **Not human-reviewed**: Most artifacts here are agent-generated and have not been reviewed for accuracy. They may contain incorrect, incomplete, or outdated information.
- **Supplementary only**: These documents are meant to aid understanding, not replace authoritative sources like the main repo's documentation or code.
- **No guarantees**: Content may be removed or reorganized without notice.

## Repository structure

```
/
├── issues/
│   └── <issue-number>/       # Artifacts for a specific GitHub issue
│       ├── repro_app.py
│       ├── repro_app_verify.py
│       ├── investigation.md
│       └── ...
├── pull-requests/
│   └── <pr-number>/          # Artifacts for a specific PR
│       ├── implementation-plan.md
│       ├── exploration.md
│       └── ...
└── references/
    └── YYYY-MM-DD-doc-description.md  # Not tied to a GitHub issue or PR
```

### `issues/<issue-number>/`

Intermediate documents and artifacts relevant to a specific GitHub issue in the `streamlit/streamlit` repository. Examples:

- Minimal reproducible scripts or snippets and reproduction steps for bugs
- Related codebase or API exploration notes
- Root-cause analyses for bugs
- Research findings and possible solution approaches
- Architecture diagrams

When an issue includes a runnable reproduction, use these exact filenames so the `st-issues` app can discover and pair them consistently:

- **`repro_app.py`**: The canonical Streamlit reproduction app entrypoint.
- **`repro_app_verify.py`**: The canonical companion script that verifies the reproduction against the running app.

Keep runnable reproduction cases minimal and self-contained by including only the code needed to demonstrate the issue and avoiding reliance on undeclared files, setup, or state outside the issue folder. Whenever possible, use only the Python standard library and packages declared as required or optional dependencies of Streamlit. If an additional third-party dependency or external setup is essential, document it clearly.

Start `repro_app.py` with a docstring that links the GitHub issue and states the expected behavior, the actual behavior, and the Streamlit versions tested.

Not every issue needs runnable artifacts, but when it does, prefer this canonical pair over issue-specific filenames.

The public `st-issues` app runs `repro_app.py` files when a viewer opts in. If a reproduction looks unsafe to run there, name it `triage_repro_app.py` (and `triage_repro_app_verify.py`) instead, which the app doesn't run. Unsafe examples: it reads secrets, environment variables, or files outside its folder, makes network requests, or starts processes. After reviewing one, copy it to the canonical name.

Don't replace files that someone else added to an issue folder. Add new files with other names instead.

Files are organized by GitHub issue number. Once the GitHub issue is closed, these artifacts remain for historical reference but may become outdated.

### `pull-requests/<pr-number>/`

Intermediate documents and artifacts relevant to a specific PR. Examples:

- Implementation plans and design decisions
- Codebase exploration notes
- Architecture diagrams
- Research findings

Files are organized by PR number. Once a PR is merged or closed, these artifacts remain for historical reference but may become outdated.

### `references/`

Documents independent of a particular GitHub issue or pull request that may be useful across multiple GitHub issues or pull requests, or for general reference. These should be:

- **Self-contained**: No dependencies on external files or GitHub issue- or pull-request-specific context
- **Named with date prefix**: Use `YYYY-MM-DD-doc-description.md` format (e.g., `2024-03-15-widget-state-deep-dive.md`)
- **Generally useful**: Relevant beyond a single GitHub issue or pull request

## Guidelines for agents

### What to upload

- Implementation plans and specs
- Design exploration documents
- Architecture diagrams and flowcharts
- Research notes and findings
- Decision logs explaining non-obvious choices
- Reproduction apps and companion verification scripts for GitHub issues

### What NOT to upload

- **Debug logs or temporary output** - Not useful for reviewers
- **Generated test artifacts** - Screenshots, recordings, test data. Exception: screenshots that show a bug reproduction or its fix (before/after) are allowed
- **Build artifacts** - Compiled code, bundles
- **Large files and videos** - Do not upload videos or other large files. Images are allowed when useful, but each image must be 5MB or smaller
- **Sensitive information** - No credentials, tokens, or secrets
- **Duplicates** - Check if similar content already exists

### Best practices

1. **Be selective**: Only upload artifacts that genuinely help readers understand the GitHub issue or pull request, or help with future development
2. **Use descriptive names**: `implementation-plan.md` > `plan.md` > `doc.md`
3. **Keep files focused**: One topic per document

## Branch policy

This `streamlit/streamlit.wiki.git` uses `master` as its default branch. Always push directly to `master` - do not create feature branches.
