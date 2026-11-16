---
author: lukasmasuch
created: 2026-11-11
status: Draft, the ground truth for public surfaces
---

# Streamlit: the agent-native data app framework

This document defines how Streamlit describes itself on every public surface: the
website, the docs, the README and PyPI page, the bundled agent skills, the blog, and
social.

## What Streamlit is

**Streamlit is the agent-native data app framework.**

**What's a data app?** An interactive application built around analytical or operational
data. It brings data, often a lot of it, into an interface where people can visualize and
explore it, run logic on it such as forecasts and models, and decide and act on the
results, for example by approving changes or writing them back. Dashboards, forecasting
tools, and review-and-approval workflows are all data apps. Unlike a static report, a data
app is live and interactive. Unlike a general web app, it starts from the data and its
logic, not the interface. And more and more, its users include AI agents as well as
people.

Coding agents now write a growing share of data apps. Streamlit is the open-source Python
framework built for that world:

- You or your coding agent write each app in plain, readable Python. Streamlit provides
  the frontend, the server, and the protocol between them, so nobody writes or maintains
  those layers per app.
- It's made for data. Hand it a pandas, Polars, Snowpark, or PySpark dataframe, and it
  becomes a fast table or chart.
- Expert skills that ship with every release guide the agents.
- Agents verify their own work, update the app as requirements change, and use the
  finished app as a tool.
- The people accountable for the numbers can read every line.
- Streamlit is batteries-included. It owns the hard parts: a well-designed, consistent
  interface, state, caching, authentication, theming, performance, security,
  accessibility, and upgrades.

Streamlit is first for the data team whose analysis colleagues now need again and again:
the forecast someone asks to rerun every Monday, or the report people should be able to
act on. For the data platform leader, it's the one standard that keeps dozens or
hundreds of those apps secure, consistent, and up to date.

Streamlit is also the No. 1 Python framework for data apps and dashboards:

- More than a million repositories on GitHub depend on it.
- It leads Python data app frameworks in downloads and GitHub stars.
- It ranked No. 1 among libraries for creating dashboards in the
  [Python Developers Survey 2024](https://lp.jetbrains.com/python-developers-survey-2024/)
  by the PSF and JetBrains.
- It is used by millions, and trusted by thousands of companies, from startups to global
  enterprises.

In the agent era that matters more, not less. With more than a million public projects to
learn from, coding agents know Streamlit well. And for a company that will run hundreds
of apps, the standard is the safe bet.

## Messaging

The first five lines are fixed and used word for word: the category, the tagline, the
short tagline, the core argument, and the credibility line. So is the accessibility
sentence in [Ready for the enterprise](#ready-for-the-enterprise). The other lines capture
an argument; rephrase them for the context. See [How we talk](#how-we-talk).

| Use               | Line                                                                                                                  | Where it goes                                       |
| ----------------- | --------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------- |
| Category          | The agent-native data app framework                                                                                   |                                                     |
| Page title        | Streamlit: the agent-native data app framework for Python                                                             | Homepage title. 57 characters fit a search result, and it adds the "Python" keyword the headline leaves out |
| Tagline           | **Built in Python. Made for people and agents.**                                                                      | Hero headline                                       |
| Short tagline     | Data apps for people and agents.                                                                                      | Where space is tight: social bios, ads, and link previews |
| Core argument     | **Generating an app is cheap. Owning it isn't.**                                                                      | Opens the section after the use cases on the homepage, and the "Why Streamlit" page |
| Credibility       | The No. 1 Python framework for data apps and dashboards.                                                              |                                                     |
| Adoption          | Used by millions. Trusted by thousands of companies, from startups to global enterprises.                             |                                                     |
| PyPI summary      | The agent-native framework for data apps and dashboards                                                               | The `description` in `lib/pyproject.toml`, and anywhere a one-line summary must stay short |
| One-liner         | The open-source Python framework for data apps and dashboards, made for people and agents, in code your team can read. | Meta description and structured data, opened with "Streamlit is" so the text names Streamlit; directory listings; and wherever a longer summary fits |
| Description       | Turn your data into interactive apps and dashboards, written in plain Python by you or your coding agent.            | Homepage subline                                    |
| For data teams    | Dashboards people trust, built on logic your team can read.                                                           | Supporting line for dashboard and BI pages          |
| Asked about BI    | For the dashboards your teams rely on, yes: as a modernization, not a one-to-one copy.                                | Answers to "Can Streamlit replace our BI tool?"     |
| People and agents | Write your business logic once. People get an app. Agents get a tool.                                                 |                                                     |
| Enterprise        | Freedom for developers. Guardrails for the enterprise.                                                                |                                                     |
| Design            | Free on the logic. Opinionated on the design.                                                                         |                                                     |
| Alternate         | Where the logic is Python, the app should be too.                                                                     |                                                     |

**Elevator pitch:**

> When your team's analysis becomes something colleagues use every week, it needs to be
> an app. An agent can generate one in minutes, but most stacks then leave you owning a
> frontend, a backend, and an API, and the numbers that run through them. With Streamlit,
> the app is plain Python your data team can read, whether you or your agent wrote it,
> and people and agents use the same app. Every upgrade improves all your apps at once, so
> a hundred apps don't mean a hundred upgrade projects.

**Boilerplate:**

> Streamlit is the open-source, agent-native framework for data apps and dashboards. Data
> teams and their coding agents use it to turn Python into production apps: dashboards
> that go beyond what BI tools can hold, forecasting apps with what-if levers,
> and workflow apps for reviews, approvals, and writeback. Apps are plain, readable
> Python, with no frontend or API layer to write. Streamlit handles the interface, state,
> caching, authentication, and upgrades, so teams maintain only their own logic. People
> use each app in the browser, and AI agents use the same app over MCP, with the same
> logic and access rules. Streamlit runs anywhere Python runs, and natively inside
> Snowflake. It is used by millions, and trusted by thousands of companies, from startups
> to global enterprises.

## What we believe

**Generating an app is cheap. Owning it isn't.** Agents made building an app nearly free.
Owning it is still expensive: the numbers have to be right, the logic has to live in the
right place, and the app has to stay secure, accessible, and maintainable as it multiplies
into hundreds. Four beliefs follow from that:

1. **The logic belongs next to the data.** Forecasts, models, approvals, and AI calls are
   Python. A data app shouldn't need a TypeScript frontend, a Python backend, and a
   contract between them, so Streamlit provides those layers once, for every app. Agents
   write the code, but people still answer for it, and each change stays small enough to
   review right next to the number it produces.
2. **Opinionated on design, great by default.** Its constraints are a feature. Streamlit
   works like a built-in design system: native charts, tables, and filters, your brand
   theme, dashboard templates, and accessibility and agent access built in. In a custom
   stack, every agent run makes its own design decisions, and hundreds of apps drift
   apart. Streamlit makes those decisions once, so agents spend their effort on the logic.
3. **Write the logic once, for people and agents.** One app packages the queries, the
   calculations, the definitions, and the rules about who may see what. People use it in
   the browser, and agents use it as a tool, with the same numbers and the same access
   rules. A custom stack needs a UI and a separate API for the same result, both built,
   secured, and kept in sync.
4. **Freedom for developers, guardrails for the enterprise.** Developers write any
   business logic in plain Python, with any library, data source, or model. Platform and
   security teams review the framework and its shared controls once, so each app's review
   covers only its own data access, rules, and writeback. Each alternative satisfies only
   one side: a custom stack gives only the freedom, and a BI tool only the control.

## What teams build

Three focus use cases lead every surface, and each has an official demo that every
surface links to. Dashboards come first on the homepage; other surfaces can order them
for their reader, such as forecasting first on a finance page. On cards and in
navigation, each goes by its short name, with a title that lists the specifics. As one
heading, they read "Dashboards, forecasting, and workflow apps". Lead with
examples over large data, such as approvals over big tables, rather than simple forms and
trackers. More examples, grouped by team, are in the
[appendix](#appendix-example-use-cases).

One story shows all three, and what the person does: a sales manager sees margin fall on
a dashboard, asks an agent to compare three price scenarios with Finance's forecasting
app, and approves the change in a workflow app.

Streamlit is also great for AI chat and agent apps over your data, ML and model tools,
and internal data tools. These are welcome on every surface, but they don't lead. See
[Built for AI chat and agent apps](#built-for-ai-chat-and-agent-apps).

**Dashboards.**

- *Title:* KPI dashboards with drill-down and cross-filtering
- *Dashboards page:* its hero keeps "Advanced dashboards that compute and act", so
  "advanced dashboards" describes the page and the capabilities, while the use case is
  named "Dashboards".
- *Demo:* https://advanced-dashboard-demo.streamlit.app/
- *Examples:* KPI, product metrics, and operating dashboards with drill-down,
  cross-filtered views over large tables, live monitoring, and the dashboards a whole
  company relies on.
- For teams on a BI tool, the message is **move your dashboards to Streamlit, and
  modernize them on the way**. See
  [Compared to BI tools](#compared-to-bi-tools-power-bi-tableau-looker-qlik).

**Forecasting apps.**

- *Title:* Simulations and models with what-if levers
- *Demo:* https://apps-that-compute-demo.streamlit.app/
- *Examples:* forecasts with what-if levers, scenario planning, pricing and demand
  simulators, and churn and risk models.
- The value is the computation, and it runs in Python next to the data. A custom stack
  would need a Python backend for it anyway. In Streamlit, the computation and the
  interface are the same code.

**Workflow apps.**

- *Title:* Review queues, approvals, sign-offs, and writeback
- *Demo:* https://apps-that-act-demo.streamlit.app/
- *Examples:* approving what an AI agent proposes, review and approval queues, forecast
  sign-offs, data-quality triage, and planning input.
- These apps need editable tables, forms, validation, and writeback, so the decision
  happens in the same app as the data, checked by the same Python logic that produced
  the numbers.

## What makes Streamlit different

### Made for data

The most basic reason to pick Streamlit: it starts from the data, so most apps need no
glue code between the data and the screen.

- **Your dataframes, as they are.** Hand a pandas, Polars, PyArrow, Snowpark, PySpark,
  DuckDB, Dask, or Modin dataframe straight to a table or a chart. NumPy arrays, database
  cursors, and plain lists and dicts work too.
- **Large tables stay fast.** Tables load rows as people scroll, and their data reaches
  the browser in a columnar format.
- **Nearly every visualization, natively.** From KPIs with sparklines to maps and charts
  inside tables. See [Built for advanced dashboards](#built-for-advanced-dashboards).
- **Edits come back as data.** Editable tables return the edited data, ready to validate
  and write back.
- **The whole Python data stack.** Query, model, and forecast with any library, in the
  same code that draws the screen.

### Built for the whole agent lifecycle

Agents no longer just write the code. They take part in every stage of an app's life, and
Streamlit is built for each one. The stages are an internal model. Public surfaces tie
each capability to a job the visitor recognizes: "ask the forecast app what happens at +5%
price", "let an agent draft the approvals for your review", "find out why this week's
numbers moved".

| Stage | What it means                                                                                                                                                       |
| ----- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Build | Models already know Streamlit's compact API, and the built-in skills keep agents on current best practices. An app is a fraction of the code of a custom stack. |
| Verify | Agents drive the running app without a browser or screenshots: they set the filters and read the numbers back as data. They also leave behind tests that run in CI. |
| Run   | One Python process, no build step. Run it on Snowflake, in your own cloud, or on Community Cloud, with built-in authentication.                                            |
| Use   | Every app is also a tool other agents can call over MCP, limited to exactly what the app shows its users. Agents read tables and charts as data, and they follow multi-step flows. They run through the app's own caches and partial reruns, so an agent's question often needs no new query and gets the same numbers people see. It works with Claude, ChatGPT (through custom connectors), Cursor, and any other MCP client. Existing apps need no code changes, and there's no second API to build, secure, and maintain. |
| Maintain | As requirements change, agents update the app, and each change is easy to review: the query, the logic, and the number on screen sit side by side in plain Python. Upgrades improve every app at once, security fixes included. Breaking changes are extremely rare, so apps keep running on new releases for years. |

**Less code to own, fewer places to break.** An agent builds a Streamlit app as plain
Python, a fraction of the code a custom stack needs: no frontend to write, no API
contract to keep in sync, and no build setup. So each app has less to maintain and fewer
places to break, and it costs fewer tokens to write and to change. One idiomatic way to
build each screen, the API models know best, and version-matched skills keep agents on a
well-trodden path. Headless checks of the running app catch mistakes before people see
them. These claims stay qualitative, and compare only with custom stacks, until the
stack benchmark in [Proof, not adjectives](#proof-not-adjectives) publishes numbers.

**Agent skills, built in.** Streamlit ships expert skills for coding agents, written by
the team that builds Streamlit. They are optimized, battle-tested, and updated in every
release:

- **Always current.** The skills match the installed version, so agents write for the
  version you actually run.
- **Expert by default.** They cover building, styling, speeding up, testing, and deploying
  apps, from layouts and theming to caching, editable tables, chat interfaces, custom
  components, and Snowflake. They also include ready-made dashboard templates.
- **One command.** It installs them into the project for Claude Code and for agents that
  read the shared `.agents` skills folder. When an app hits an error, Streamlit itself
  suggests installing them.
- **Ask for Streamlit.** Agents load the skills reliably when the request mentions
  Streamlit, or when it invokes the skill directly. Every example prompt on a public
  surface does one or the other.
- **Better apps with every release.** When the skills improve, every app that agents build
  or change afterward improves too.

A custom stack is assembled from many libraries, each documented separately, if at all.
No single expert guide covers the whole app, so the result differs from one run to the
next.

### Built for AI chat and agent apps

Agents meet Streamlit in two ways. Other agents use your app as a tool, as in the
lifecycle above. And your app can have its own assistant built in, answering questions
over your data. The site covers these on two pages, `/agents` and `/generative-ai`, that
link to each other.

- **Chat:** a chat input and message containers (`st.chat_input`, `st.chat_message`).
- **Streaming:** answers appear as the model writes them (`st.write_stream`).
- **Progress:** show each step the assistant takes, as a timeline or a compact summary
  (`st.status` and `st.expander`, each with `type="step"` or `type="compact"`).
- **Feedback:** let people rate an answer (`st.feedback`).
- **Any model or framework:** call any model or agent framework from Python, or Cortex
  on Snowflake.

The built-in assistant works through your Python code. It doesn't operate the app's own
interface; see [Not yet; don't mention](#not-yet-dont-mention).

*Demo:* https://agent-app-demo.streamlit.app/ is an AI analyst for a fictional retailer.
Its steps appear in a timeline, answers stream in with live charts, and the purchase
orders it drafts wait for a person to approve. It plays back scripted analyses, with
every number computed in Python, and calls no model. So present it as a demo of the app
experience, not of a model's answers. It's secondary to the three official demos: link it
from AI and agent pages, not from the homepage use cases.

### Built for advanced dashboards

Every release makes Streamlit faster and more capable for demanding dashboards. These
features are hard to rebuild correctly in each app, so Streamlit solves them once in the
framework, and every dashboard gets them for free, including access for agents:

| Strength          | What it means                                                                                                                                                     |
| ----------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Large data        | Tables load rows as people scroll. Charts receive data in an efficient columnar format. Heavy parts of the page load only when needed.                           |
| Fast to load      | Page sections load in parallel. Cached data refreshes in the background, so nobody waits on a stale query. Caching works with async functions too. Loading skeletons show the layout right away. |
| Fast to use       | Only the section that changed reruns, and one section can refresh another. Inputs can skip reruns until people apply their choices, so heavy queries run once. |
| Rich interactions | Select points on a chart, or rows in a table, to cross-filter and drill down. Filters, tabs, and sections live in the URL, so every view can be shared.           |
| Visualization     | Native charts for nearly every visualization: KPIs with sparklines, standard and statistical charts, maps and 3D geospatial layers, diagrams, and charts inside tables. ECharts is recommended, with Altair, Plotly, and the wider Python ecosystem supported. Charts switch to faster rendering on their own as data grows. |
| Layout            | Responsive grids, cards, dialogs and side drawers, menus, and pagination.                                                                                        |
| Agent access      | Every dashboard is also a tool for agents, with no code changes. Ask an agent why this week's numbers moved, and it sets the dashboard's own filters and reads the KPIs, tables, and charts back as data. It runs through the same caches and partial reruns, so it gets the same numbers people see, often without a new query. |

### Ready for the enterprise

These are the guardrails that make Streamlit a safe standard. They hold wherever an app
runs: on Snowflake, in your own cloud, or on Community Cloud. Snowflake's governance adds
another layer on top; see [Best on Snowflake](#best-on-snowflake).

**Stable for years.**

- Breaking changes are extremely rare. The vast majority of apps keep running on new
  Streamlit releases for years, and every upgrade brings them new features, performance
  improvements, and security fixes.
- An API is removed only when very few apps use it, and only after deprecation warnings
  well in advance, with a clear path to its replacement.

**Your brand, one experience.**

- The design comes from the framework, not from each app, so every app looks consistent,
  however many teams and agents build them.
- Theme Streamlit to your brand once, with your colors, fonts, chart palettes, and
  spacing, and share that theme across all your apps.
- Filtering, sorting, drilling down, editing, and navigating work the same way in every
  app, so people learn them once.

**Secure by default, maintained for you.**

- **Scanned continuously.** Static security analysis runs on every change and every
  week, and AI-driven security scans regularly review the Python server and the web
  frontend.
- **Patched centrally.** Streamlit's own dependencies, including the entire web frontend
  it ships, are checked for known vulnerabilities daily. Fixes ship in regular releases,
  so upgrading Streamlit brings them to every app. Your app's own Python packages stay
  yours to manage.
- **Secure defaults.** Data access runs on the server, so credentials never reach the
  browser. Protection against cross-site request forgery is on. Embedded HTML runs no
  scripts unless you opt in, and unsafe link and image URLs are blocked.
- **Responsible disclosure.** Researchers report vulnerabilities through Snowflake's bug
  bounty program.

**Agent access under the app's own rules.**

- An agent gets no more than the app gives a person in the browser: the same pages,
  widgets, and data. It changes data only through the app's own buttons and forms, so the
  app's validation and writeback logic apply.
- Identity comes from the deployment's trusted headers (`server.trustedUserHeaders`), so
  an agent sees what that user may see. Without identity, the agent's session is
  anonymous.
- Requests from web pages are refused unless their origin is on the app's allow-list
  (`server.corsAllowedOrigins`).
- One setting turns agent access off for an app (`server.enableAgentApi`).

**Accessible by default.** Streamlit targets WCAG 2.2 Level A and AA for its commands and
default themes, and publishes an ongoing audit, known gaps included. WCAG 2.2 is the
newest version of the standard that Section 508 and EN 301 549 build on.

Public surfaces and the WCAG inventories in the wiki use the first sentence word for
word. Conformance belongs to each app, so it never becomes a claim about the library.

- Keyboard and screen-reader support.
- Alt text for every image, chart, map, table, and embed. The built-in skills tell agents
  to write it.
- Default themes checked for contrast, and controls that meet minimum target sizes.
- Page landmarks, a skip link, and visible focus rings.

## Why Streamlit wins

### Compared to custom web stacks (React or Next.js with an API)

**A custom stack is free to generate and expensive to own.**

| Benefit                         | What it means                                                                                                                       |
| ------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| One layer instead of three      | Teams write plain Python instead of a frontend, a backend, and the API contract between them: far less code to generate, review, and keep in sync, and fewer tokens to pay for. |
| Made for data                   | Hand a pandas, Polars, Snowpark, PySpark, or DuckDB dataframe straight to a table or a chart. A custom stack serializes the data for an API, then wires it into a data grid and a charting library by hand. |
| Batteries included              | Widgets, charts, data tables, forms, layouts, navigation, state, caching, authentication, theming, chat, and testing all ship natively and work together. A custom stack mixes and matches a UI kit, a charting library, a data grid, form, state, and auth libraries, and more, each with its own versions, docs, and upgrade cycle, and agents pick a different combination on every run. |
| Fewer ways to go wrong          | Built-in expert skills and one idiomatic way to build each screen, instead of countless valid architectures that differ on every run. Agents verify the running app headlessly before they hand it over. |
| Your data team can read it      | The query and the number sit side by side, not scattered across components, hooks, and routes.                                     |
| Dashboard performance built in  | Lazy loading, background refresh, partial reruns, and cross-filtering are solved once, not rebuilt slightly differently per app.   |
| Secure and accessible by default | One scanned and centrally patched web frontend, with server-side data access and a WCAG 2.2 A and AA target with a published audit, instead of hundreds of frontend packages and choices that each app gets right only by luck. |
| Great design by default         | Opinionated on design: every app looks great and consistent, with a shared brand theme and the same interaction patterns. In a custom stack, every app, and every agent run, brings its own layout, date pickers, tables, and menus. |
| Upgrades, not migrations        | Bump one version, and every app gets better and keeps running for years. Custom stacks face framework and dependency migrations in every app. |
| Agents can use it               | Every app is also an MCP tool with the browser's access rules, caches, and partial reruns, instead of a second API to build, secure, maintain, and optimize. |
| Escape hatches                  | For a bespoke screen, drop a React build into the app as a custom component. Add your own API routes, middleware, and startup hooks through ASGI support, or mount the app into FastAPI or Starlette. |

**Choose a custom stack when:**

- the UI itself is the product
- the app is customer-facing at large scale
- it must be mobile-first or work offline
- it has specific design requirements that Streamlit's components and theming can't meet,
  even with custom components

### Compared to BI tools (Power BI, Tableau, Looker, Qlik)

**Dashboards that compute and act, built with agents, in Python your team can read.**

Move your dashboards to Streamlit, and they come out better than the original. Together
with Snowflake, Streamlit covers much of what teams use a BI tool for:

- governed data and metrics, including semantic views where you use them
- Snowflake's access controls
- interactive filtering and drill-down
- live refresh
- sharing and embedding

On top of that, it adds what BI tools weren't built for:

- **Real logic:** your existing Python models, libraries, and tests, and the whole Python
  ecosystem for forecasts and AI, instead of a formula language.
- **More ways to visualize:** native charts, maps, and diagrams, plus the whole Python
  visualization ecosystem, instead of one vendor's chart catalog.
- **Dashboards that act on your logic:** editable tables, forms, approvals, and
  writeback, validated by the same Python code that produced the numbers.
- **Code, not clicks:** every filter, drill-down, and view is Python that's versioned,
  reviewed, and tested, and agents change it from a request in plain words.
- **Agents can ask your dashboards:** an assistant sets the filters and reads the numbers
  through the dashboard's own logic, instead of guessing at the warehouse schema.
- **Open source:** no per-seat licenses. You pay for the compute you use.

In comparison tables, describe writeback as "built mainly for reading, with writeback in
some tools" for BI, and as "writeback validated by the same Python code that produced
the numbers" for Streamlit.

Treat a move as a modernization, not a one-to-one copy:

1. Rebuild the dashboards that matter, on the same governed data and metrics.
2. Check the numbers against the original.
3. Add what BI couldn't hold: your Python models and logic, AI, writeback through that
   logic, and access for agents.
4. Retire the reports nobody opens, and leave one-off questions to chat.

A BI tool still fits drag-and-drop self-service exploration by people who don't want
code, and pixel-precise paginated reports.

### Compared to dashboards built in chat

**A chat report is a snapshot. An app is what your team relies on.**

Most dashboards generated in chat are one-off reports: a page that renders in the browser,
with the data from one conversation baked in. You can share it, but it doesn't refresh,
nobody answers for its logic, it isn't tested, and it can't take action. Ask the question
in chat. When the answer needs to stay live, take new parameters, be reviewed and tested,
or write decisions back, it becomes a Streamlit app.

## Who it's for

| Audience                           | Why Streamlit                                                                                                                       |
| ---------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| Data teams: data scientists, analysts, and data engineers | Keep the logic in Python and SQL, the languages you already review. Agents handle the interface, and there's no TypeScript to maintain. |
| Data platform leaders              | One open-source standard for hundreds of apps: flexible for developers, one framework and set of shared controls to review once, upgraded and patched as a fleet, and running where your data lives. |
| Python developers, and ML and AI engineers | The whole Python ecosystem, chat and streaming for AI apps, async and partial reruns for speed, custom components and ASGI routes for the edges, and built-in testing. |
| Coding agents and their platforms  | The API models know best, built-in skills, and headless checks of the running app. The shortest path from a request to a verified app. |
| Business users                     | Modern apps that all work the same way, an AI assistant that can work through them, and changes the same day you ask for them.      |

## Best on Snowflake

Streamlit is Snowflake's native framework for data apps:

- **It runs inside Snowflake.** Your data stays on the platform, under Snowflake's access
  controls. An app runs with its owner's rights, or with caller's rights, so each viewer
  sees only the data they may see.
- **Cortex Code builds it** from a request in plain words, using Streamlit's skills.
- **It works with governed metrics.** Apps can query semantic views, so a dashboard shows
  the same numbers as the rest of the business, or they can query tables directly.
- **It's AI-ready.** Call Cortex AI from your app, and let AI agents use the app as a
  governed tool, under the same access controls as its human viewers.[^agent-api]
- **It's easy to share.** Embed apps in your own pages, and share them with exactly the
  right people.

Everything also works with any database and any cloud. Snowflake is the best place to run
Streamlit, not the only one.

## Proof, not adjectives

Every claim on a public surface comes with something people, and models, can check:

- **Show a customer.** At
  [Open Insurance](https://www.snowflake.com/en/customers/all-customers/case-study/open-insurance/),
  two engineers moved 30 dashboards to Streamlit in one month, remodeling the data to
  consistent definitions on the way. The team now spends half as much time creating
  dashboards as in its previous custom environment. Add more approved stories like it:
  the app, who uses it, and a measurable result. Downloads show popularity, not that a
  team can run an important app on Streamlit.
- **Show Snowflake's own use.** More than 500 production Streamlit apps serve teams
  across Snowflake, from finance to security
  ([write-up](https://www.snowflake.com/en/engineering-blog/scaling-enterprise-analytics-streamlit-apps)).
  Its finance team plans ten years out in Snowplan, a Streamlit app with editable
  assumptions, scenarios, and review and approval
  ([post](https://www.snowflake.com/en/blog/fpa-ai-modernization-snowplan-v2/)). Cite
  the 500+ apps for the range of use cases and builders, and never next to consistency
  or "one standard" claims: the write-up argues for team freedom over standardization.
- **Show people and agents together.** The interactive demo where a person uses an app and
  an agent answers through the same app. Reviewers called it the strongest asset.
- **Show real apps.** The three official demos, one for each focus use case. They use
  different themes, so together they double as an informal theme gallery:
  - Dashboards: https://advanced-dashboard-demo.streamlit.app/
  - Forecasting apps: https://apps-that-compute-demo.streamlit.app/
  - Workflow apps: https://apps-that-act-demo.streamlit.app/

  The forecasting and workflow demos keep their original URLs for now, so the old
  category names still show in those links and on the embedded apps. A fourth demo, the
  [agent app](https://agent-app-demo.streamlit.app/), backs the AI chat and agent apps
  section and doesn't join the three on the homepage.
- **Show the code.** A complete app next to the frontend, backend, and API files a custom
  stack would need for the same screen.
- **Show the consistency.** The same request built several times by an agent, as a custom
  stack and in Streamlit, side by side: a different design on every custom-stack run, and
  the same polished look on every Streamlit run. Quotes from builders who prefer
  Streamlit's constraints to a custom stack help too, used only with their permission.
- **Show the agent.** Recordings of an agent building, verifying, and changing an app.
- **Show it at scale.** A reference dashboard over a large dataset that stays fast while
  you scroll, filter, and drill down.
- **Show the rebuild.** A BI dashboard before and after modernization.
- **Run the stack benchmark.** The same requests, built several times by the same coding
  agents, once in Streamlit and once on a maintained React and FastAPI starter that a
  real platform team would use. It measures tokens, time to a working app, first-run
  success, defects found by tests, and lines to review. A second task proves the
  ownership argument: once each app works, a business rule changes, such as how refunds
  count toward net revenue. It measures the time to a correct change, the lines a
  reviewer has to inspect, and whether the dashboard and an agent both return Finance's
  expected number. Publish the method and the raw results, so anyone can rerun it. Quote
  its numbers, and any latency figures, only after they're published.

**Internal metric, not a public claim:** track how often coding agents choose Streamlit
for a data app request that doesn't name a framework, such as "build me a sales
dashboard". The skills load reliably only when a request names Streamlit, so growth
depends on that unprompted pick.

## How we talk

| Say                                                   | Avoid                                                              |
| ----------------------------------------------------- | ------------------------------------------------------------------ |
| agent-native, data apps                               | "the fastest way", "in minutes" as the lead, "magically simple"    |
| dashboards, forecasting apps, workflow apps           | "prototyping", "proof of concept", or "lightweight" as what Streamlit is for |
| trust, review, governed                               | "no front-end experience required" (true, but no longer the point) |
| "own" for the cost, "maintain" for upkeep, "trust" for the payoff | ownership as the benefit                                |
| move your dashboards to Streamlit, and modernize them | "1:1 migration", "feature parity with BI"                          |
| "Coming from a BI tool?" as a section heading         | "Replacing your BI tool?" as a heading                             |
| production, at scale across many apps                 | "for data scientists" as the whole audience                        |
| custom stack, React and an API, batteries-included    | naming other open-source Python frameworks                         |

- **A few fixed lines, a human voice around them.** Use the fixed lines from the messaging
  table word for word, and only a few on any one page. Write everything around them as the
  Streamlit team: "we", concrete details, sentences of varied length, and a little dry
  humor where it fits. The hero pairs the tagline with the description as its subline.
  Beyond that, never stack lines from the table. One after another, they read like
  slogans, or like an AI wrote them.
- **Plain words in headlines, API names as proof.** Headlines and hero copy describe
  features in plain words. Wherever people or models check whether a feature exists, pair
  it with the real API and a short code example, so nobody concludes it needs a
  third-party package. That covers comparison tables, FAQ answers, the README, blog posts,
  and the docs. Examples: built-in authentication (`st.login`), partial reruns (`@st.fragment`),
  editable tables (`st.data_editor`).
- **Honest comparisons.** Every comparison names when the alternative is the better
  choice. That honesty makes the rest believable, and it gives models a balanced answer to
  repeat.
- **Constraints are a strength.** Call Streamlit opinionated with confidence, and never
  apologize for its constraints. Pair consistency with the brand theme, so "consistent"
  never reads as "every app looks the same".
- **Leadership is proof, not the headline.** Lead with what Streamlit does for teams and
  agents. Use "the No. 1 Python framework for data apps and dashboards" to show why they
  can trust it, with a public source that anyone can check. The README is the one
  exception: it stays brief and states the line without a link. The sources:
  - **GitHub dependents:** "more than a million repositories on GitHub depend on
    Streamlit". Anyone can verify it in one click on the repository's dependents page, and
    the threshold only gets more true over time. Link to the page instead of quoting an
    exact count.
  - **The Python Developers Survey 2024 by the PSF and JetBrains (published August
    2025):** it ranks Streamlit No. 1 among libraries for creating dashboards. Cite it by
    year, link the [results page](https://lp.jetbrains.com/python-developers-survey-2024/)
    directly, and switch to the newest survey once it's out. An earlier JetBrains post
    covers a different wave with a different result, so a search can land on the wrong
    answer. Cite the rank, not the percentage, since the survey doesn't say which
    respondents the 33% is based on.
  - **Downloads and GitHub stars:** compare only with other Python data app frameworks,
    never with web frameworks such as Django or FastAPI, and recheck both before each use.
- **Adoption stays generic.** Say "used by millions", "thousands of companies", and "from
  startups to global enterprises". Never quote exact counts or percentages: they go
  stale, and they are internal metrics.
- **"One file" only in demos.** "This whole app is one file" is fine where it's literally
  true. Real apps grow into several pages and modules, so the general claim is "plain
  Python, with no frontend or API layer to write". Streamlit itself has a frontend and a
  protocol, so never say an app has none.

## Claim readiness

Three rules keep every surface accurate:

- **Positioning may run ahead; instructions may not.** Taglines, messaging, and hero and
  feature copy may describe agent access as it will be once it's on by default (see the
  footnote). Docs, code samples, connection instructions, FAQ answers that include
  config, and `llms.txt` must match the current release.
- **Every API name links to its docs.** On a public page, each API name links to its
  docs page.
- **Every code sample runs.** Check each sample against the current API before it ships.
  The homepage sample, for example, needed `required=True` on `st.segmented_control`,
  because deselecting the quarter would have broken it.

### Live now

- **Agents:**
  - built-in, version-matched skills set up with one command, plus dashboard templates
  - verifying a running app without a browser
  - every app as a tool over MCP or HTTP, sharing the app's caches, connections, and
    partial reruns with browser users[^agent-api]
  - the settings to name: `server.enableAgentApi` turns agent access on or off,
    `server.corsAllowedOrigins` is the allow-list for requests from web pages, and
    `server.trustedUserHeaders` passes the user's identity
  - headless testing
  - less code to maintain, fewer places to break, and fewer tokens than a custom stack,
    stated qualitatively
- **Data:**
  - pandas, Polars, PyArrow, Snowpark, Snowpark pandas, PySpark, DuckDB, Dask, and Modin
    dataframes passed directly to tables and charts
  - editable tables that return the edited data
- **Dashboards and performance:**
  - lazy-loading tables
  - caching with background refresh
  - partial, parallel, and event-scoped reruns
  - inputs that skip reruns until people apply their choices
  - async-aware caching, and `asyncio` inside app scripts (no top-level `await`)
  - chart and table selections for cross-filtering
  - views shared by URL
  - responsive grids, flex rows for filter bars and toolbars
    (`st.container(horizontal=True)`), dialogs and side drawers, and loading skeletons
  - native charts across ECharts, Altair (built on Vega-Lite), and Plotly, plus maps and
    3D geospatial layers, Graphviz and Mermaid diagrams, chart columns in tables, and
    metric sparklines (`st.metric` with `chart_data`)
  - ECharts, Altair, and built-in charts that switch to faster rendering on their own as
    data grows
- **AI chat and agent apps:**
  - chat (`st.chat_input`, `st.chat_message`) and streaming (`st.write_stream`)
  - step-by-step progress (`st.status` and `st.expander`, each with `type="step"` or
    `type="compact"`)
  - feedback on answers (`st.feedback`)
- **Enterprise:**
  - breaking changes extremely rare, apps that keep running on new releases for years, and
    APIs removed only when very few apps use them, after deprecation warnings
  - built-in authentication
  - a brand theme shared across apps
  - opinionated, consistent design in every app by default
  - security scans on every change, weekly, and AI-driven
  - Streamlit's own dependencies, including its web frontend, checked daily, with fixes in
    regular releases
  - secure defaults
  - disclosure through Snowflake's bug bounty program
  - a WCAG 2.2 A and AA target for its commands and default themes, with a published,
    ongoing audit
- **Extensibility:**
  - custom components (Components v2), including dropping an existing React build into the
    app's folder
  - custom API routes, middleware, and startup hooks through ASGI support
  - mounting into FastAPI or Starlette
- **Snowflake:**
  - running inside Snowflake with owner's rights, or caller's rights on the container
    runtime
  - semantic views through SQL
  - Cortex AI
  - embedding and sharing
- **Credibility:**
  - the No. 1 Python framework for data apps and dashboards, with a public, dated source:
    - more than a million repositories on GitHub that depend on Streamlit, verifiable on
      its dependents page. On 2026-11-12 the page showed 1,014,693 repositories, more than
      ten times any other Python data app framework. That comparison is internal only.
    - No. 1 among libraries for creating dashboards in the Python Developers Survey 2024
      by the PSF and JetBrains, with more than 25,000 responses
    - as of October 2026, more PyPI downloads than the other Python data app frameworks
      combined
  - used by millions, and trusted by thousands of companies, from startups to global
    enterprises. Internal metrics back this, but public copy never quotes them.
  - "Battle-tested" skills, as tone only

### Known limits

These go in the docs, not in marketing copy:

- Agent access treats apps that use built-in authentication as signed out for now.
- Agent access gets identity from the deployment's trusted headers
  (`server.trustedUserHeaders`).
- Cloud-hosted assistants such as Claude and ChatGPT connect from their providers'
  clouds, so the app must be on public HTTPS. Apps on localhost or behind a VPN work only
  with local clients such as Claude Code and Cursor.
- Snowflake CoWork, Cortex Agents, and the AI Gateway require OAuth for MCP servers, and
  the agent API doesn't support OAuth yet. The Cortex Code CLI works today, through
  `cortex mcp add`.
- Agents can't select points in charts or rows in tables. They drill down through the
  app's filters and other inputs instead.
- `streamlit skills` installs into the project's `.agents/skills` and `.claude/skills`
  folders. It doesn't write an `AGENTS.md` index yet.
- Agents load the skills reliably only when the request mentions Streamlit or invokes the
  skill.
- Caller's rights on Snowflake (`snowflake-callers-rights`) works on the container runtime
  only.
- Lazy dataframes (Snowpark, Snowpark pandas, PySpark, DuckDB, Dask, Modin, and Polars
  LazyFrame) show their first 10,000 rows, with a note, until the app collects them.

### Not yet; don't mention

- assistants that operate the app they live in
- apps rendering inside chat assistants
- browser-agent integrations
- author-declared agent tools
- benchmark numbers, including token counts, error rates, and first-run success rates
  compared to custom stacks
- pass rates for the skills

### Never

- **Overclaims:**
  - "WCAG compliant", "Section 508 compliant", or "fully accessible". Conformance belongs
    to each app, and known gaps remain.
  - "Built to WCAG 2.2", "meets WCAG", or any other wording that reads as a conformance
    claim for the library. Use the fixed accessibility sentence instead.
  - "Zero vulnerabilities" or "unhackable".
  - A patch-time guarantee or SLA.
  - Compliance certifications for the open-source library itself.
  - Implying Streamlit patches an app's own Python packages.
- **Unqualified or unmeasured claims:**
  - "The No. 1 data app framework" without "Python". We lead among Python data app
    frameworks, not across all stacks.
  - "Leads Python app frameworks" without "data". Read literally, it includes web
    frameworks such as Django and FastAPI.
  - "Every app is one file" as a general claim.
  - "Any visualization" or "any data size". Say "nearly every visualization" and "large
    data", with no row counts until benchmarks are published.
  - Percentages for tokens or errors before the stack benchmark publishes them, and token
    or error comparisons with other Python frameworks.
  - Exact adoption counts or percentages, such as developer or user counts, or the 2024
    "over 90% of the Fortune 50" figure.
  - "The only framework whose apps are MCP servers".
  - Multiples such as "10x" without published data.
- **Things Streamlit doesn't do:**
  - "Replaces your access controls".
  - An automated BI converter, or parity with BI suites.
  - "No breaking changes", or a percentage of apps that keep working, unless the method
    is published. "Extremely rare" is the claim.
- **Competitors:** naming the Python frameworks we lead.

## Appendix: example use cases

More examples for each focus use case, grouped by the team that would ask for them. Use
them for industry and team pages, sales conversations, and demo planning, and lead with
the data-heavy ones, as in [What teams build](#what-teams-build).

- **File each example where people spend most of their time.** Some straddle two areas:
  pipeline monitoring with a rerun button is a dashboard and a workflow, and model
  evaluation is a dashboard and a review queue.
- **Link the public source when one exists.** Snowflake's
  [write-up of its internal apps](https://www.snowflake.com/en/engineering-blog/scaling-enterprise-analytics-streamlit-apps)
  covers revenue retention, sales pipeline, product metrics, feature adoption, campaign
  performance, and vulnerability tracking. The
  [Snowplan post](https://www.snowflake.com/en/blog/fpa-ai-modernization-snowplan-v2/)
  names workforce planning, treasury cash forecasting, and M&A scenarios.
- **Regulated work is an example, not a claim.** Clinical reviews, KYC cases, and
  compliance work show what teams build. Never imply that Streamlit makes such an app
  compliant.

### Dashboards

- **Finance:** ARR, MRR, and retention; P&L and budget versus actuals; cloud and warehouse
  cost tracking.
- **Sales and marketing:** pipeline and quota attainment; campaign performance and lead
  attribution; territory views.
- **Product and customer:** product usage and engagement metrics; feature adoption,
  funnels, and cohorts; A/B test results; customer health scores; support volume and
  satisfaction.
- **Operations and supply chain:** inventory and fulfillment; store, fleet, or plant
  performance; coverage maps.
- **Data platform:** pipeline health and latency; data quality and freshness; usage and
  access.
- **Security and compliance:** vulnerability and findings tracking; audit and control
  status.
- **ML and AI:** model performance and drift; evaluation results; agent run monitoring.

### Forecasting apps

- **Finance:** revenue and cash forecasts; long-range and headcount planning; budget and
  M&A scenarios.
- **Sales and marketing:** bookings forecasts; pricing and promotion simulators; marketing
  mix and budget allocation.
- **Supply chain:** demand forecasting; inventory and replenishment optimization; capacity
  planning; delivery routing.
- **Risk:** credit and portfolio risk; stress tests; insurance pricing models.
- **Research and engineering:** Monte Carlo and process simulations; optimization;
  sensitivity analysis.
- **Customer:** churn and propensity models; lifetime value.
- **Industry-specific:** energy load forecasting; site selection; staffing and roster
  planning.

### Workflow apps

- **Approvals:** expenses, discounts, and price exceptions; data access requests; forecast
  and budget sign-off.
- **Reviewing AI output:** agent-proposed actions such as replenishment orders;
  document-extraction checks; labeling and annotation.
- **Case and exception review:** fraud and transaction alerts; insurance claims; clinical
  reviews; compliance and KYC cases.
- **Data stewardship:** data-quality triage; master and reference data edits; mapping
  tables; reruns and backfills.
- **Planning input:** targets and quotas; budget submissions; manual forecast overrides.
- **Finance operations:** reconciliation; invoice matching; month-end close checklists.
- **Operations:** inventory adjustments; order holds and releases; supplier onboarding.
- **Platform admin:** self-serve data requests; access provisioning; cost controls.

[^agent-api]: In the current release, the agent API is still experimental and off by
    default (`server.enableAgentApi`), and Snowflake's Cortex Agents can't connect to it
    yet. Both change in an upcoming release, which makes agent access stable and on by
    default, so positioning copy already describes it that way. Docs, code samples, and
    config answers follow the current release until then; see
    [Claim readiness](#claim-readiness).
