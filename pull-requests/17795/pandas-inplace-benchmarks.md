# pandas `inplace=` replacement: benchmarks and parity

Measurements behind the choices in PR #17795. Setup: a 1M × 20 float64 DataFrame, best of 5 runs, on macOS arm64.

## Cost of `inplace=True` vs. the alternatives

| Operation | pandas 3.1 (inplace / alternative) | pandas 2.2 (inplace / alternative) | Used in PR |
|---|---|---|---|
| Column rename → `df.columns = [...]` | 0.18 / 0.09 ms | 0.11 / 0.02 ms | Assignment (keeps `columns.name`) |
| Index label rename → `df.index = df.rename(index=...).index` | 78 / 77 ms | 92 / 155 ms | Neither; see below |
| Index label edit → `df.index.delete(pos).insert(pos, v)` | 85 ms (rename) / 0.6 ms | 107 ms (rename) / 0.6 ms | `delete`/`insert` |
| Row deletion → `df = df.drop(...)` | 7.7 / 7.7 ms | 7.4 / 7.6 ms | Return the new frame |
| `reset_index` → `df = df.reset_index()` | 0.48 / 0.50 ms | 0.48 / 64 ms | Version gate: `inplace` only on pandas < 3 |

On pandas 3, Copy-on-Write makes every non-inplace alternative as cheap as `inplace=True`. That's the reason PDEP-8 deprecates `inplace`. On pandas < 3, `inplace` only avoids a copy for `reset_index` and `rename(index=)`.

## Index edit parity: `delete`/`insert` vs. `rename(index=..., inplace=True)`

Compared with `pd.testing.assert_frame_equal` on pandas 3.1.0, 2.2.3 and 1.5.3. Cases: int, uint64, float, int→float, str, datetime, tz-aware datetime, categorical (new category), categorical (existing category), RangeIndex, `None` into str/datetime/int, and str into int.

- **pandas 3.1:** identical in every case.
- **pandas 2.2 / 1.5.3:** identical except for two cases where `delete`/`insert` keeps the dtype and `rename` lost it:
  - uint64 stays uint64; `rename` produced int64.
  - An existing-category `CategoricalIndex` stays categorical; `rename` produced object.

  Both match what `rename` produces on pandas 3.1.
- **Duplicate labels:** `rename` relabeled every row that shared the old label. `delete`/`insert` relabels only the edited row, which matches what the editor shows.

A list rebuild (`pd.Index(index.tolist())`) was rejected: it loses uint64 on pandas 3.1, because pandas 3.1's `rename` keeps the dtype through the private `array._cast_pointwise_result`.

## Scripts

- `bench_inplace.py`: compares `inplace` with its alternatives for each operation.
- `bench_index_edit.py`: compares the index-edit strategies.
- `index_edit_parity.py`: runs the parity cases above (run it under each pandas version with `uv run --no-project --with pandas==X`).
