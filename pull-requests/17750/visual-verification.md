# PR #17750: visual verification of ECharts dark-mode theming

Screenshots taken with Playwright against `make debug`, in Streamlit's default light and dark themes. "Before" is `develop` at `524eb67`, "after" is this PR. In both, the bar, heatmap, and funnel in the second row have a selected item.

| Image | Shows |
| --- | --- |
| [dark-mode-before-after.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17750/dark-mode-before-after.png) | Full repro page in dark mode. Look at the outside funnel labels, the sunburst and funnel separators, the selected bar/heatmap/funnel outlines, the line markers, and the candlesticks. |
| [light-mode-before-after.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17750/light-mode-before-after.png) | The same page in light mode. Only the outside funnel label color and the candlestick colors change. |
| [details-before-after.png](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17750/details-before-after.png) | Dark-mode axis pointer chips and data view panel before and after; legend with a toggled-off series and a scrolling legend in both themes; candlestick and sunburst in both themes; and the hover toolbar sitting above an ECharts toolbox without covering it. |

Repro apps:

- [echarts_theme_repro.py](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17750/echarts_theme_repro.py): funnel (outside and inside labels), sunburst, candlestick, selectable bar/scatter/heatmap/funnel/sankey/pictorialBar, line with a cross axis pointer, and a toolbox with a data view. Open with `?embed_options=dark_theme` for dark mode.
- [echarts_legend_repro.py](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17750/echarts_legend_repro.py): a legend with one series toggled off, and a scrolling legend.
