# `st.stop()` in widget callbacks: compatibility research and verification

Background for [#18452](https://github.com/streamlit/streamlit/pull/18452), which makes `st.stop()` in a widget callback skip the rerun and keep the page. Agent-generated on 2026-12-19, not human-reviewed.

## Behavior before the change (Streamlit 1.68.0)

- **Full-app callbacks blank the page.** Callbacks run at the start of a new run, before the script body. When one calls `st.stop()`, the body never runs and the run finishes as a full run. The browser then clears every element the run didn't resend. Only what the callback drew stays, for example a logout callback's "Logged out" line or a form-validation error. The sidebar and the form disappear too.
- **Dialogs open over a blank page.** A dialog opened from `on_click` whose callback ends in `st.stop()` shows over an empty app. Dismissing it leaves a page with no widgets, so only a keyboard rerun (R) or a reload recovers.
- **Fragment and dialog callbacks already kept their content in the browser.** Fragment cleanup only clears children of fragment blocks the run resent, and a stopped fragment run resends none. AppTest and the agent API dropped that content anyway, so the three clients disagreed.

## Who uses `st.stop()` in callbacks

We looked at about 5,900 Python files from GitHub code search. A script flagged files where `st.stop()` is reachable from a function passed to `on_click`, `on_change`, `on_submit`, or `on_select`, and the 72 flagged files were read by hand. After dropping name collisions, dialog paths that run later in a dialog rerun, and forks, 51 genuine in-callback uses remained. Most repos have 0–2 stars.

| Category | Count | Effect of the change |
|---|---|---|
| Relies on the blank page (exit, logout, final screens) | 15 | Cosmetic: the message shows above the old page until the next interaction |
| Wants to skip the rerun or keep the page | 7 | Fixed |
| Uses it like `return` or an error guard | 27 | Same or better: the error shows and the page stays usable |
| Unclear | 2 | Probably cosmetic |

**Relies on the blank page:**
- **Logout (4):** these clear state, sometimes write "Logged out", then stop. After the change the signed-in page stays visible until the next click. Examples: [Ecologic3/puzzlehunt-web](https://github.com/Ecologic3/puzzlehunt-web/blob/c106bfc600f7dfe79f7009982dd75c2fc369ae28/views/login.py#L96) and [an AWS digital-thread sample](https://github.com/aws-solutions-library-samples/guidance-for-digital-thread-using-graph-and-generative-ai-on-aws/blob/b3c4535ca3f08ca5483fc72c1c0fca7cd12b6fb1/src/genai-chatbot-app/main.py#L159).
- **Quit or exit buttons (5):** for example `on_click=lambda: st.stop()` in [NBA-Imposter-Game](https://github.com/huzayfa-jasat/NBA-Imposter-Game/blob/8233f2491123b2469f32850ebdab9d943e13c17c/app.py#L144). After the change these buttons do nothing visible.
- **Final screens (5):** "bye" when a chat ends, game over, "Thanks for signing up".
- **Usage gate (1):** the blank page hides a Generate button once a limit is hit; after the change the button stays and still works.

**Wants to keep the page:** an `on_select` callback whose first line is `st.stop()` ([msquaredds/TestPlotlyRerun](https://github.com/msquaredds/TestPlotlyRerun/blob/bd88f33e8b8970b442ce60f3632992ae7e667cc3/main.py#L12)), a slider callback that ignores changes in an "init" state, and four apps that open a dialog from `on_click` and stop. Today all of those open the dialog over a blank page.

**Way back for apps that want the blank page:** drop `st.stop()` from the callback and let the script body draw the exit screen. Or set a flag in the callback and call `st.stop()` in the body.

## Discussions

- Nobody has reported the blank page as a bug, and nothing in the docs mentions `st.stop()` in callbacks.
- A [2023 forum post](https://discuss.streamlit.io/t/managing-error-in-callback-function-with-form/43413/1) put `st.stop()` in a form callback and complained that "the form is no more accessible so we can't update the input text". The change fixes that case.
- `st.button("Stop", on_click=st.stop)` inside a fragment was suggested on the forum ([thread](https://discuss.streamlit.io/t/how-to-stop-screen-refresh-after-clicking-a-button/103989/4)) and in [#11030](https://github.com/streamlit/streamlit/issues/11030#issuecomment-2777376578). It's fragment-scoped, so the browser behavior doesn't change.
- Many threads ask how to avoid reruns, for example the [FAQ on preventing reruns](https://discuss.streamlit.io/t/faq-how-to-prevent-app-reruns/63916). None suggests `st.stop()` in a callback.

## Manual verification of #18452 (Playwright, local build)

- **Page kept:** callbacks in the main script, a form, and a fragment all keep the page. A later normal rerun shows what the stopped callbacks stored.
- **Timers:** a `run_every` fragment keeps ticking after a stopped callback. This works because the frontend restores the timers the full-run `NewSession` cleared.
- **Callback output:** toasts show and leave the page intact. An ordinary element a stopping callback writes, such as `st.warning`, replaces the first element of the page. That's why the docs steer the pattern toward dialogs and toasts.
- **Dialogs:** a dialog opened by a stopping callback shows over the page, reruns on its own, and dismisses back to the full page.
- **Downloads across sessions:** session A stops in a callback while showing a download button, and session B reruns twice, so its orphan cleanup runs twice. A's download still works. Without the ref restore, the download is canceled with a 404.
- **Slow first load:** clicking a stopping callback during a slow first load opens the dialog at once (about 0.07 s), and the page still finishes drawing about 3 s later. Without the cut-short fallback the page stays half drawn. This relies on AppSession's flag, because with `runner.fastReruns` the click runs on a new ScriptRunner.

## Known limits

- A widget key set in a stopping callback doesn't reach the browser. The widget keeps showing its old value and sends it back on the next rerun, which also fires its `on_change`. The docs warn against it.
- Keyed reruns (`st.rerun("<key>")` from a callback) share the cut-short-page gap that this PR fixes for `st.stop()`. A possible follow-up is to apply the same AppSession flag there.
