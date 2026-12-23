# Connection test measurements

The benchmark ran all 277 connection tests three times per configuration on macOS at `9b7fe4ef72`. [Connection test change](https://github.com/streamlit/streamlit/pull/18582)

| Configuration | Median |
| --- | ---: |
| Original setup and worker pool | 1.08 s |
| Test-local configuration mocks | 0.94 s |
| Test-local configuration mocks and isolated threads | 0.86 s |

Coverage runs took 2.49 s before the change and 1.98 s after it. Both runs reported identical coverage. The tests retain file isolation because they modify browser globals and mock modules.
