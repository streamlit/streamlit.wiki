# Dataframe CSV export benchmark

The exporter groups complete CSV rows into batches of up to 65,536 UTF-16 code units. A row that exceeds the limit gets its own write.

[Streamlit issue #10521](https://github.com/streamlit/streamlit/issues/10521)

## Results

Times are medians of three runs after one warm-up. Each dataframe has 15 columns.

| Browser | Rows | Download path | Before | After |
| --- | ---: | --- | ---: | ---: |
| Edge | 20,000 | Native writer | 4.403 s | 0.136 s |
| Edge | 20,000 | Adapter download | 1.825 s | 0.202 s |
| Edge | 50,000 | Native writer | 13.254 s | 0.352 s |
| Edge | 50,000 | Adapter download | 9.315 s | 0.400 s |
| Chrome | 50,000 | Native writer | 7.894 s | 0.346 s |
| Chrome | 50,000 | Adapter download | 10.896 s | 0.380 s |

Both browsers made 38 native writes for 50,000 rows after the change, down from 50,002. Edge made 17 native writes for 20,000 rows, down from 20,002. The before and after file digests matched for every timed download.

## Method

The test used the same seeded data on develop commit 4cdfbf441e and patch commit 97d68c8c9c. It used headless Edge 159.0.4402.72 and Chrome 159.0.8154.113 on macOS. The native test writes to an origin-private file in place of the Save dialog. The adapter test disables the native picker and uses the adapter's browser download.

The original Windows Edge Save dialog case still needs verification.
