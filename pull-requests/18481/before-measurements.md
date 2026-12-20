| case | desc | EC chart | EC canvas | EC parent | EC overflow/scroll | VG chart | VG parent | VG overflow/scroll |
|---|---|---|---|---|---|---|---|---|
| b1 | card in 2x2 cell, grid row_height=150 | 350 | 350 | card 316 | chart bottom +107px vs card no scroll | 227 | card 316 | chart bottom -16px vs card no scroll |
| b2 | chart in 2x2 grid.cell(), row_height=150 | 350 | 350 | gridCell 316 | chart bottom +34px vs gridCell no scroll | 316 | gridCell 316 | chart bottom 0px vs gridCell no scroll |
| b3 | direct grid child, row_height=200 | 350 | 350 | gridCell 200 | chart bottom +150px vs gridCell no scroll | 200 | gridCell 200 | chart bottom 0px vs gridCell no scroll |
| b4 | st.container(height=300) | 350 | 350 | root 300 | chart bottom +66px vs root scrolls stVerticalBlock 365/298 | 268 | root 300 | chart bottom -16px vs root no scroll |
| b5 | st.container(height=300) + caption | 350 | 350 | root 300 | chart bottom +104px vs root scrolls stVerticalBlock 403/298 | 230 | root 300 | chart bottom -16px vs root no scroll |
| b6 | st.card(height=300) | 350 | 350 | card 300 | chart bottom +102px vs card scrolls stCardScrollBody 353/238 | 232 | card 300 | chart bottom -16px vs card no scroll |
| b7 | st.tabs(height=300) | 350 | 350 | tabPanel 260 | chart bottom +106px vs tabPanel scrolls stTabPanel 366/260 | 244 | tabPanel 260 | chart bottom 0px vs tabPanel no scroll |
| b8 | st.container(height=300, horizontal) | 350 | 350 | root 300 | chart bottom +66px vs root scrolls stHorizontalBlock 365/298 | 268 | root 300 | chart bottom -16px vs root no scroll |
| b9 | st.container(height=300) + 220px sibling | 350 | 350 | root 300 | chart bottom +196px vs root scrolls stVerticalBlock 495/298 | 138 | root 300 | chart bottom -16px vs root no scroll |
| c1 | top level | 350 | 350 | - |  no scroll | 350 | - |  no scroll |
| c2 | grid.cell() in content-row grid | 350 | 350 | gridCell 350 | chart bottom 0px vs gridCell no scroll | 350 | gridCell 350 | chart bottom 0px vs gridCell no scroll |
| c3 | card in content-row grid | 350 | 350 | card 418 | chart bottom -16px vs card no scroll | 350 | card 418 | chart bottom -16px vs card no scroll |
| c4 | st.columns | 350 | 350 | - |  no scroll | 350 | - |  no scroll |
| c5 | horizontal, short sibling | 350 | 350 | - |  no scroll | 350 | - |  no scroll |
| c6 | horizontal, 500px sibling | 500 | 500 | - |  no scroll | 500 | - |  no scroll |
| c7 | st.tabs (content) | 350 | 350 | tabPanel 366 | chart bottom 0px vs tabPanel no scroll | 350 | tabPanel 366 | chart bottom 0px vs tabPanel no scroll |
| c8 | st.expander | 350 | 350 | - |  no scroll | 350 | - |  no scroll |
| c9 | top-level st.card | 350 | 350 | card 418 | chart bottom -16px vs card no scroll | 350 | card 418 | chart bottom -16px vs card no scroll |
| c10 | st.container(height='stretch') | 350 | 350 | - |  no scroll | 350 | - |  no scroll |
| c11 | st.form | 350 | 350 | - |  no scroll | 350 | - |  no scroll |
