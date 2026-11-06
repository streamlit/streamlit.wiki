# PR #17915: rounded ECharts bar corners

Manual check of `theme="streamlit"` bar rounding (radius = half of the theme's `baseRadius`) across bar layouts and `baseRadius` values.

- [bar_rounding_app.py](bar_rounding_app.py): Test app with 13 bar layouts (vertical, horizontal, grouped, stacked, negative, dataset, thin bars, histogram, showBackground, time axis, inverse axes, author `borderRadius`, DataFrame source). Switch `theme.baseRadius` and `theme.base` in the config to compare.
- [medium-sm-full.png](medium-sm-full.png): Light theme, default radius (`medium`).
- [medium-dark-full.png](medium-dark-full.png): Dark theme, default radius. Shows the final behavior, including the square-top histogram. The 13th chart (DataFrame source) is cut off at the bottom; see the crop below.
- [none-dark-full.png](none-dark-full.png), [small-dark-full.png](small-dark-full.png), [large-dark-full.png](large-dark-full.png), [full-dark-full.png](full-dark-full.png): Dark theme with `baseRadius` set to `none`, `small`, `large`, and `full`.
- [medium-dark-04.png](medium-dark-04.png): Crop of the screenshot-style horizontal chart with a DataFrame source and an inverse category y axis, default radius.
- [large-dark-04.png](large-dark-04.png): Crop of the screenshot-style horizontal chart with `baseRadius="large"`.

**Caveat:** Every full-page shot except `medium-dark-full.png` was taken before two later changes: the histogram exclusion and the DataFrame case (so they show 12 charts). In `medium-sm-full.png` and the `small`, `large`, and `full` shots, the zero-gap histogram (`barCategoryGap: "0%"`) still shows rounded tops; the final code keeps it square, as `medium-dark-full.png` shows.
