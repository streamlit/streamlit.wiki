# No-op rerun probe for PR #17822

Manual check for [PR #17822](https://github.com/streamlit/streamlit/pull/17822) ("[fix] Skip reruns when widget values don't change"). A test app counts its own reruns. Playwright scripts then run interactions that leave a widget's value unchanged and report whether the run counter went up.

## Files

- `app.py`: Repro app. It increments `st.session_state.runs` on every run, shows it as `RUNS=<n>`, and renders the widgets under test.
- `probe.py`: No-op interactions for `st.multiselect` and `st.slider` (close via Escape, outside click, or Tab; thumb press without moving; ArrowLeft or Home at the minimum; range-slider thumb press).
- `probe_widgets.py`: No-op interactions for the other widgets: `st.tabs(on_change="rerun")`, `st.text_area`, `st.color_picker`, `st.date_input`, `st.number_input`, `st.dataframe(on_select=...)`, and `st.plotly_chart(on_select=...)`.
- `probe_isolated.py`: Repeats the `st.color_picker` outside click and the `st.date_input` re-pick, each on a fresh page, so earlier interactions can't affect them.
- `probe_plotly.py`: Double-clicks a Plotly chart that has no selection and prints the run counter before and after.

## How to run

1. Copy the files into `work-tmp/noop_rerun_probe/` of a Streamlit checkout. Run all commands from the repo root.
2. Start the app:

   ```bash
   make debug work-tmp/noop_rerun_probe/app.py
   ```

3. In a second terminal, run the probes against the app URL that `make debug` prints (default `http://localhost:3001`):

   ```bash
   uv run python work-tmp/noop_rerun_probe/probe.py http://localhost:3001
   uv run python work-tmp/noop_rerun_probe/probe_widgets.py http://localhost:3001
   uv run python work-tmp/noop_rerun_probe/probe_isolated.py
   uv run python work-tmp/noop_rerun_probe/probe_plotly.py
   ```

   `probe_isolated.py` and `probe_plotly.py` always use `http://localhost:3001`. `probe_widgets.py` also saves a `df_after_sort.png` screenshot of the dataframe into `work-tmp/noop_rerun_probe/`.

## Reading the output

`probe.py` and `probe_widgets.py` print one line per interaction: `RERUN` or `no rerun`, then the run counter before and after (for example `no rerun (3 -> 3)`). `probe_isolated.py` and `probe_plotly.py` print the counter values directly.

- **Before the fix:** every no-op interaction printed `RERUN`.
- **After the fix:** every no-op interaction prints `no rerun`.
- **Controls:** lines marked `CONTROL ... (real change)` change the value and must still print `RERUN`. The other `CONTROL` lines (clicking the selected radio option and picking the selected selectbox option) already skipped the rerun before the fix and print `no rerun` both before and after.

`probe_plotly.py` also prints browser console lines that contain `noop-probe`. Only temporary debug logging added during the investigation emitted those, so with the PR code it prints just the counters and the chart's drag mode.
