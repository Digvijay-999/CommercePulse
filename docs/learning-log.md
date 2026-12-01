# Learning log

Short, plain-language notes on the ideas behind each phase. Under each one, write the idea
again in your own words. If you can explain it simply, you understand it.

## Phase 1: Foundation

### Random seed

A computer can't really "roll dice". It uses a formula that produces numbers that *look* random.
The **seed** is the starting number for that formula. Same seed → exactly the same "random"
numbers, in the same order, every time.

Our generator takes every random decision (who visits, when, what they buy) from one random
number generator started with the seed (`20261124` by default). So the same seed gives the
same data, down to the last byte. That's what makes our data **reproducible**: anyone can
regenerate exactly the data you tested, and a bug you find today will still be there tomorrow.
A different seed gives a different but equally realistic shop.

My explanation:

### Parquet (and why not CSV)

Parquet is a file format for tables, like CSV, but built for analytics:

- **It stores types.** A CSV is just text: `19.99`, `2026-08-01` and `00042` are all strings
  until someone guesses what they are. Parquet records that `price` is a decimal(12,2) and
  `event_date` is a date, so every tool reads the same values.
- **It is stored by column**, not by row. A query like "total revenue" only reads the
  revenue column and skips the rest. That makes it much faster.
- **It is compressed.** Our 276k events are about 5 MB instead of tens of MB as CSV.
- **"Missing" is clear.** Parquet has a real null. In CSV, an empty cell could be null, an
  empty string or a mistake.

My explanation:

### DuckDB

DuckDB is a database that runs **inside your program**. There's no server to install or start.
The whole database is one file (`data/warehouse/synthetic.duckdb`). It's built for analytics:
it can scan millions of rows quickly, and it can read Parquet files directly with SQL
(`select * from 'data/raw/synthetic/raw_events.parquet'`).

Think of it as "SQLite for analytics". It's great for a project like this, where one person or
one API reads a lot of data but nobody writes to it at the same time.

My explanation:

### dbt: `source()`, `ref()` and staging models

**dbt** turns SQL `select` statements (called *models*) into tables in the database, in the right
order, and tests them. You write the `select`. dbt writes the `create table` for you.

- **`source()`** points at data that dbt did *not* build: our raw Parquet files.
  `{{ source('raw', 'raw_events') }}` means "the raw_events file listed in `_sources.yml`".
  This is where dbt's world starts.
- **`ref()`** points at another dbt model: `{{ ref('stg_events') }}`. dbt sees these links,
  builds models in the right order (staging before facts), and draws the dependency graph.
  We don't use `ref()` yet. Phase 2 models will use `ref('stg_events')`.
- **A staging model** is the first, thin layer on top of a source: one staging model per
  source table. It only cleans the shape: casts to the right types, trims text, renames if
  needed. **No business logic** (no "what counts as an order"). Everything later builds on
  staging, never on the raw files directly. So if the raw format changes, only staging changes.

My explanation:

### What each test proves

**dbt tests** (in `data_pipeline/dbt/models/staging/_staging.yml`, run by `dbt build`):

- **`not_null`** on a column proves that column never has an empty value. For example, every
  event has an `event_id`, a timestamp and a `user_id`.
- **`accepted_values`** proves a column only contains values from a fixed list. For example,
  `device_category` is only `desktop`, `mobile` or `tablet`. `source` may only be the source
  you're building (`COMMERCEPULSE_SOURCE`), which proves sources never mix in one warehouse.
- **`unique`** on `event_id` checks that no event appears twice.
- **`severity: warn`** tests *expect* to find problems: the rows we planted on purpose
  (20 missing session ids, 30 unknown event names, 25 duplicates, 10 purchases without an order
  id). A warning with exactly those counts proves the test can *see* bad data. Phase 3 will
  handle those rows properly.

**pytest tests** (in `data_pipeline/tests/test_generator.py`, run by `uv run pytest`):

- **Same seed twice → identical files.** Proves the generator is deterministic (compares
  SHA-256 fingerprints of the files).
- **Different seed → different data.** Proves the seed really controls the data. It isn't
  ignored, and the data isn't hard-coded.
- **Manifest row counts = Parquet row counts.** Proves the manifest tells the truth about
  the files it describes. Later pipeline steps can trust it for reconciliation.
- **Tiny run works.** Proves the generator doesn't crash on the smallest possible input
  (1 user, 1 session, 1 day, and no products viewed at all).
- **Files follow the contract.** Proves the columns, their order and their Parquet types match
  the data dictionary, every date is inside the manifest's date range, `event_date` is the UTC
  date of `event_timestamp`, every item belongs to an existing event, and order fields
  (transaction id, revenue, currency) appear only on purchases.
- **Planted invalid rows match the manifest.** Proves the "known" bad rows really are known:
  counting them in the files gives exactly the numbers the manifest and the docs promise.
- **Purchase revenue = sum of its items.** Proves the money is consistent: every order's
  revenue equals price × quantity added up over its items. It deals with the planted bad rows
  on purpose (duplicates compared once, negative prices checked to be off purchases), so it
  can't pass or fail by luck.

My explanation:

## Phase 2: Core data modeling

### Grain

The **grain** of a table is the answer to "what is ONE row?". Say it in one sentence, starting
with "One row per …":

- `fct_sessions`: one row per session (a `user_id` + `session_id` pair).
- `fct_orders`: one row per order.
- `fct_order_items`: one row per item in an order.

Knowing the grain tells you how to count. `count(*)` on `fct_orders` *is* the number of orders,
because each row is one order. `count(*)` on `fct_order_items` is the number of items, not orders.
That's why every model's description in our dbt docs starts with its grain.

My explanation:

### Fact table

A **fact table** stores things that *happened*, one row per happening, with the numbers you
want to add up (revenue, quantity, event counts) plus the details you want to slice by (date,
device, channel). Our three facts are built in layers:

```
raw Parquet → staging (clean shape) → intermediate (remove bad rows) → facts (one row per session / order / item)
```

Facts are the tables metrics come from. Raw events are too messy (duplicates, missing ids) to
count directly.

My explanation:

### Why joins can multiply rows

A join puts a row from table A next to **every** matching row from table B. If one order has
two items, the order appears **twice** after the join. Tiny example with 2 orders:

`fct_orders`

| order_id | purchase_revenue |
|---|---|
| A | 30 |
| B | 50 |

`fct_order_items`

| order_id | item | item_revenue |
|---|---|---|
| A | hat | 10 |
| A | mug | 20 |
| B | lamp | 50 |

`fct_orders join fct_order_items using (order_id)`:

| order_id | purchase_revenue | item | item_revenue |
|---|---|---|---|
| A | **30** | hat | 10 |
| A | **30** | mug | 20 |
| B | 50 | lamp | 50 |

The real revenue is 30 + 50 = **80**. But `sum(purchase_revenue)` after the join gives
30 + 30 + 50 = **110**: order A was counted twice. This is called **fan-out**. The fix: sum
order revenue from `fct_orders` alone (80), or item revenue from `fct_order_items` alone (80).
Never add those two together either (80 + 80 = 160, also wrong). Our dbt test
`assert_order_revenue_equals_item_revenue` joins them on purpose, but then groups back to one
row per order before comparing.

My explanation:

### ROW_NUMBER deduplication

`row_number() over (partition by event_id order by event_timestamp)` numbers the rows **inside
each group of the same event_id**: 1, 2, 3… It doesn't remove anything by itself:

| event_id | event_timestamp | copy_number |
|---|---|---|
| evt_1 | 10:00 | 1 |
| evt_1 | 10:00 | 2 ← duplicate |
| evt_2 | 10:05 | 1 |

- `partition by event_id` = "start counting again for each event_id".
- `order by event_timestamp` = "which row is number 1".

Then "keep only `copy_number = 1`" leaves exactly one copy of every event. We don't delete the
others. `int_events_flagged` labels them `duplicate_event_id`, so we can count them (25) and
nothing disappears silently. `int_session_events` then keeps only the rows labelled `kept`.

My explanation:

### CTEs (`with … as`)

A **CTE** (common table expression) is a named step inside one query:

```sql
with purchases as (
    select * from int_session_events where event_name = 'purchase'
)
select count(*) from purchases
```

`purchases` exists only while this query runs. CTEs let you write a long query as small steps
that read top to bottom, each with a name that says what it holds. `fct_orders.sql` and the
funnel SQL in `docs/metric-definitions.md` are built this way.

My explanation:

### Fallback order IDs

An order is identified by its `transaction_id`. But 10 planted purchases lost theirs. They are
still real orders with real money, so dropping them would make revenue too low. Instead each
one gets a **fallback id** made from something that *is* unique: its own event id
(`fallback_evt_000014726`). `is_fallback_order_id = true` marks them, so you can always see and
count them (exactly 10). The prefix `fallback_` can never be confused with a real `txn_…` id.

And because duplicate events are removed *before* orders are built, the 5 duplicated purchases
don't become extra orders: same event_id → one copy → one order.

My explanation:

### Check yourself

1. `fct_sessions` has 120,000 rows. What does one row mean, and why is `count(*)` on it the
   number of sessions?
2. You join 2 orders to their 5 items and run `sum(purchase_revenue)`. How many rows does the
   join have, and why is the sum wrong?
3. Two identical rows both have `event_id = evt_7`. What `copy_number` does each one get, and
   which one do we keep?
4. A purchase arrives without a `transaction_id`. What `order_id` does it get, and why don't we
   just drop it?

## Phase 3: Quality checks and marts

### Window functions (ROW_NUMBER, LAG, MIN() OVER)

A normal `group by` squashes many rows into one. A **window function** keeps every row and adds a
value computed from a group of rows *around* it (its "window"). `over (partition by …)` says
which rows form the group; `order by` inside it says in which order to look at them.

Example: one user's orders.

| order | order_date | `row_number()` | `lag(order_date)` | `min(order_date)` |
|---|---|---|---|---|
| o1 | 15 May | 1 | null | 15 May |
| o2 | 3 Jun | 2 | 15 May | 15 May |
| o3 | 20 Jul | 3 | 3 Jun | 15 May |

(each with `over (partition by user_id order by order_date)`, except `min`, which only needs
`partition by user_id`)

- **`ROW_NUMBER()`** numbers the rows 1, 2, 3… inside each group. We use it to keep one copy of a
  duplicated event (Phase 2) and to find a buyer's first order (`order_number = 1`) in
  `mart_purchase_cohorts`.
- **`LAG(x)`** gives `x` from the *previous* row in the group (null for the first). It answers
  "compared with last time?", e.g. days since the previous order: `order_date - lag(order_date)`.
  We don't need it in a model yet, but it's the standard tool for "time between steps".
- **`MIN(x) OVER (partition by …)`** writes the group's minimum on *every* row. In
  `mart_purchase_cohorts` it puts the user's first order date next to each of their orders, so
  each order can say "I'm 2 months after your first one".

My explanation:

### Strictly ordered funnel

A funnel counts how far sessions get: view a product → add to cart → start checkout → buy. Our
rule: **a step counts only if it happens strictly after the previous step**, in the same session.

| Session | Events in time order | Reaches |
|---|---|---|
| A | view, cart, checkout, purchase | all 4 steps |
| B | view, **checkout**, **cart**, purchase | view and cart only |
| C | checkout, cart, view | view only |
| D | view at 10:00, cart at 10:00 (same moment) | view only |

Session B is the interesting one: the cart comes after the view, so it counts. But the checkout
happened *before* the cart, and no checkout comes after it, so the funnel stops at cart. B's
purchase is still a real order with real money. It just didn't follow the funnel. That's why
`mart_funnel.reached_purchase` (4,585) is a bit lower than converted sessions (4,598). The
difference (13) is exactly the planted out-of-order sessions that bought something, and
`quality_summary` shows it as `funnel_purchase_gap`.

`int_session_funnel.sql` finds each step as "the first event of this kind **after** the previous
step's time" (`event_timestamp > prev.view_at`). The `>` (not `>=`) is what makes equal timestamps
not count. We proved the unit test catches it: changing `>` to `>=` makes it fail.

My explanation:

### Cohorts and incomplete windows

A **cohort** is a group of people who started at the same time. Ours: buyers grouped by the
month of their first order. Then we ask: of May's 725 new buyers, how many bought again in
June (month 1), July (month 2)…?

The trap is the **edge of the data**. Our data ends on 27 October. October isn't over, so we can't
know yet how many people will buy in October. If we showed "May cohort, month 5 (October): 2%",
it would look like people stopped buying, when really we just haven't seen the rest of the
month. So a cell is **complete** only if the *last day* of its month is inside the data. Incomplete
cells get `repeat_buyers = null`, not 0, and the dashboard will hatch them. A real 0 ("we watched
the whole month and nobody came back") and an unknown are different things. Mixing them up is a
classic analytics bug.

With our data, 10 of the 30 cohort cells are complete: May months 1–4, June 1–3, July 1–2 and
August 1.

My explanation:

### Additive vs non-additive metrics

A metric is **additive** if you can add up the parts to get the whole. Revenue is additive:
June's revenue + July's revenue = June–July revenue. Orders and sessions too, because every
session belongs to exactly one day.

Two kinds of numbers are **not** additive:

- **Distinct counts.** 500 users on Monday and 500 on Tuesday doesn't mean 1,000 users: someone who
  came on both days is one person. So no mart stores users. The API counts
  `count(distinct user_id)` on `fct_sessions` over the whole filter in one go.
- **Rates.** Day 1: 1 order out of 10 sessions (10%). Day 2: 10 orders out of 1,000 sessions (1%).
  The average of the rates is 5.5%, but the real rate is 11 / 1,010 = **1.1%**. So the marts store
  only the numerator and denominator (`converted_sessions`, `sessions`), and the API sums both
  *before* dividing.

My explanation:

### Warn vs error

Not every problem should stop the pipeline.

- **Error** = *our* bug. Two rows for the same order in `fct_orders`, an item without an order, a
  row count that doesn't match the manifest. If that happens, the numbers are wrong, so the build
  must fail loudly.
- **Warn** = a known quirk of the *source* data that we handle on purpose: 25 duplicate events, 20
  events without a session id, 30 unknown event names, and so on. Crashing on those would mean
  the pipeline never runs on real data. Instead we count them and show them.

`quality_summary` lists both kinds, one row per check. It also catches the sneaky case: if a
tolerated check finds a *different* number than the manifest says was planted (say 19 duplicates
instead of 25), our detection is broken, so its status becomes `fail` and the build stops.

My explanation:

### Reconciliation

**Reconciliation** means checking the same number in two independent ways and making sure they
agree, like checking your bank app against your receipts. `reconcile.py` follows the data down
every layer: manifest → raw Parquet → staging → intermediate → facts → marts. At each layer it
compares counts and revenue with numbers computed straight from the raw files by separate,
hand-written SQL that never touches a dbt model.

If a layer loses or doubles rows (a bad join, a wrong filter), its line turns `FAIL` and the
script exits with code 1, which stops `uv run poe refresh`. Expected differences, like the funnel
gap, are written into the expectation ("converted sessions − 13"), so a correct gap passes and a
wrong one fails.

My explanation:

### Check yourself

1. A session has `view_item` at 9:00, `begin_checkout` at 9:01 and `add_to_cart` at 9:02. Which
   funnel steps does it reach, and why?
2. The data ends on 27 October. Why is the May cohort's month 5 shown as incomplete (empty)
   instead of as its real count so far?
3. Monday has 1 order from 10 sessions, Tuesday 10 orders from 1,000 sessions. What is the
   conversion rate for both days together, and why can't you average 10% and 1%?
4. `quality_summary` finds 25 duplicate events, and the manifest planted 25. Is that a `pass`, a
   `warn` or a `fail`? What if it found 24?

## Phase 4: Read-only API

### FastAPI vs Express

FastAPI is Python's version of what Express does in Node: it listens for HTTP requests and calls
your function for each path. The big difference: in FastAPI you **declare** what a request must
look like (with Python type hints), and FastAPI checks it for you before your function runs.

| Express (Node) | FastAPI (Python) |
|---|---|
| `app.get("/api/v1/funnel", (req, res) => …)` | `@router.get("/funnel")` above a function |
| `express.Router()` + `app.use("/api/v1", router)` | `APIRouter()` + `app.include_router(router, prefix="/api/v1")` |
| `req.query.device` (always a string, you check it) | a typed field `device: str \| None`, already checked |
| middleware that opens a DB connection and closes it | a dependency with `yield` (`get_db` in `db.py`) |
| `res.json({...})` | `return {...}`; the `response_model` shapes and documents it |
| `app.use(errorHandler)` | `@app.exception_handler(...)` in `main.py` |
| `node server.js` / `nodemon` | `uvicorn` / `uvicorn --reload` (`uv run poe api`) |
| Swagger needs extra packages | `/docs` is built in, made from the same type hints |

Our endpoints are plain `def`, not `async def`, because DuckDB waits on the disk ("blocking").
FastAPI runs plain `def` endpoints in a thread pool, so one slow query doesn't freeze everyone.

My explanation:

### Pydantic validation

**Pydantic** turns "a bag of strings from the URL" into a checked Python object. In
`filters.py`, `Filters` says: `start_date` is a date, `page_size` is a whole number from 1 to
100, `sort` must be one of five words. If any rule fails, your function never runs.

We validate in two steps:

1. **Shape** (Pydantic, no database): is `2026-13-01` a real date? Is `page_size` ≤ 100? Is
   `start_date` ≤ `end_date`? Is every parameter one we know (`extra="forbid"`)?
2. **Values the data decides** (`check_against_warehouse`): is the date inside the data's coverage?
   Is `phone` a device the warehouse actually has? The allowed lists come from the warehouse, not
   from a list we typed, so a new channel in the data is allowed automatically.

Both steps answer the same way, so the dashboard has only one error format to handle.

My explanation:

### Query parameters and 422

In `/api/v1/products?category=Books&page=2`, everything after `?` is a **query parameter**. They
arrive as text, and anyone can type anything there. **422 Unprocessable Content** means "I
understood your request, but these values are not acceptable". Our 422 answer has a readable
`message` (`query.device: 'phone' is not allowed. Allowed: desktop, mobile, tablet`) and a
`detail` list the frontend can read field by field.

Compare: **404** = no such path, **422** = bad values, **503** = the API is fine but the warehouse
isn't available right now (missing, half-built, or locked by a build).

My explanation:

### Parameterized queries and SQL injection

**SQL injection** happens when user text is glued into a SQL string. If the code did
`f"... order by {sort}"` and someone sent `sort=revenue; DROP TABLE x`, the database would
receive two commands, and the second deletes a table.

We never glue user text into SQL:

- Values travel **separately** from the SQL, as parameters: `where device_category = $device`.
  DuckDB treats `$device` as a value, never as SQL. So `mobile' OR '1'='1` would just be a strange
  device name that matches nothing (and validation rejects it with 422 before any SQL runs).
- Column names can't be parameters, so sorting uses a **whitelist**: `sort` must be one of five
  enum values, and each one maps to a fixed piece of SQL (`SORT_SQL` in `routes.py`).
  `revenue; DROP TABLE x` isn't one of the five, so it's a 422 before any SQL runs.

My explanation:

### Why the database is opened read-only

`duckdb.connect(path, read_only=True)` means this connection *cannot* change anything. Even if a
bug or an attack got SQL through, `DROP TABLE` would fail with "read-only mode". It's a second
lock behind the first one (parameters + validation). A test proves it: it tries `create table`
through the API's own connection and expects an error.

We also open **one short connection per request** and close it right after. On Windows, DuckDB
locks the whole file while a writer has it open. Short connections mean `uv run poe build` can
get the file between requests. If a build holds it right now, the API answers 503 with a clear
message instead of crashing.

My explanation:

### Pagination and sorting

There are 89 products, and later maybe thousands. **Pagination** sends one page at a time:
`page=2&page_size=20` means rows 21–40 (`limit 20 offset 20`). The answer also says
`total_items` and `total_pages`, so the table can show "page 2 of 5". `page_size` is capped at 100
so nobody can ask for a million rows at once.

Sorting must be **stable**: if two products have the same revenue, which one comes first? Without
a rule the database may answer differently each time, and a product could show up on page 1 *and*
page 2. So we always add `item_id` as a tie-breaker. A test walks through all pages and checks
every product appears exactly once.

My explanation:

### CORS

Browsers protect you: JavaScript from one website (origin) may not read answers from another
origin unless that server says it's OK. That's **CORS** (Cross-Origin Resource Sharing). The
React dev server runs on `http://localhost:5173`, the API on `http://localhost:8000`: different
ports = different origins. So the API says "I allow `http://localhost:5173`, GET only"
(`CORSMiddleware` in `main.py`). Any other website gets no permission header, so the browser
blocks it. Like the `cors` package in Express, but with one exact origin instead of `*`.

CORS only matters in browsers. `curl` or Python can still call the API; that's fine, it's
read-only and serves no private data.

My explanation:

### Testing an API

FastAPI's **TestClient** calls the app directly in Python, without starting a server (like
`supertest` in Express). Our tests (`backend/tests/test_api.py`) check three kinds of things:

1. **Numbers are right.** For each endpoint, an independent SQL query straight on the `fct_`
   tables (not the marts the API reads) must give exactly the same numbers, for several filter
   combinations. Money and rates are rounded in SQL (revenue and AOV 2 decimals, rates 4), so
   the comparisons are exact, no "almost equal".
2. **Bad input is refused.** Bad dates, unknown devices, `page_size=101`, injection attempts: all
   must be 422, and afterwards every table still exists.
3. **Promises hold.** The connection is read-only, a missing warehouse gives 503, every response
   has `source` and `metric_version`, and `metric_version` equals the one in
   `docs/metric-definitions.md`.

To check the tests themselves, we broke the code on purpose (averaged daily conversion rates
instead of summing first) and watched 5 tests fail. A test that can't fail proves nothing.

My explanation:

### Check yourself

1. Someone calls `/api/v1/products?sort=revenue; DROP TABLE x`. Name two separate things that
   stop this from deleting a table, and the status code that comes back.
2. Why does the API compute users with `count(distinct user_id)` on `fct_sessions` instead of
   adding up a users number per day?
3. The dashboard sends `/api/v1/overview?category=Books`. What comes back, and why is that better
   than silently ignoring `category`?
4. `dbt build` is running and holds the warehouse file. What does `/api/v1/health/ready` answer,
   and why do short, per-request connections make this rare?

## Phase 5: Dashboard

### Components and props

A **component** is a function that returns what should be on screen. In plain JavaScript you'd write
a function that builds HTML with `document.createElement` and `appendChild`. In React you return
HTML-like code (JSX) and React builds and updates the page for you.

```tsx
// plain JS:  function kpiCard(label, value) { const div = document.createElement("div"); ... return div; }
function KpiCard({ label, value, definition }: { label: string; value: string; definition: string }) {
  return <div className="kpi"><dt>{label}</dt><dd>{value}</dd></div>;
}
// used like an HTML tag:
<KpiCard label="Orders" value="4,598" definition="Distinct orders…" />
```

**Props** are the function's arguments, written like HTML attributes. The `{ label: string; … }`
part is TypeScript: it says which props exist and what type each has. Forget one or pass a number
where a string belongs, and `npm run build` stops with an error before anything reaches a browser.

Our components: `Header`, `FilterBar`, `KpiCard`, `CohortMatrix`, and `Panel`, which every chart and
table sits in. `Panel` shows "Loading…", the error, or "No data" itself, and only calls the page's
code once the data is really there, so no page can forget a state.

My explanation:

### State and hooks

**State** is a value that, when it changes, makes React draw the component again. In plain JS you'd
change a variable and then update the DOM by hand. In React you call the setter and React redraws.

```tsx
const [measure, setMeasure] = useState("sessions");    // Overview: which line the trend shows
<select value={measure} onChange={(e) => setMeasure(e.target.value)}> … </select>
```

Functions whose names start with `use` are **hooks**: React's way of giving a component memory or
access to something outside it. We use `useState` (local memory), `useSearchParams` (the URL), `useId`
(unique ids for `aria-` links) and `useQuery` (data from the API). Rule: call hooks at the top of a
component, never inside an `if`, because React tells them apart by their order.

My explanation:

### TanStack Query and caching

Plain JS would be `fetch(url).then(r => r.json()).then(draw)`, plus your own loading flag, error
handling, retries, and a check that an old answer doesn't overwrite a newer one. TanStack Query does
all of that:

```tsx
useQuery({ queryKey: ["/api/v1/overview", { device: "mobile" }], queryFn: () => apiGet(...) })
// gives you: isPending, isError, error, data
```

The **query key** is the cache's label. Same key = same data, so the Header and the FilterBar both
ask for `/metadata` and only one request goes out. Our key holds the exact parameters, so changing a
filter makes a new key (new request), and switching back to an earlier filter shows the cached answer
instantly. `staleTime: 60_000` reuses an answer for a minute (the warehouse only changes on a refresh).
A 422 isn't retried (asking again gives the same "bad filter"), but a 503 or a network error is.

My explanation:

### URL state

The global filters are not React state. They live in the URL:
`/channels?start_date=2026-06-01&device=mobile`. Every view reads its filters from there
(`useSearchParams`, which is like `new URLSearchParams(location.search)`), and changing a filter just
rewrites the URL. That gives three things for free: copying the link shares the exact view, the back
button undoes a filter change, and every page always agrees on the filters, because there's only one
place they are stored. The navigation links carry the four global filters to the next page.

The API answers **422 to any parameter it doesn't know**, so `paramsFor()` in `src/api/params.ts` keeps
only what each endpoint accepts: `category`, `page` and `sort` only go to `/products`, and `/metadata`
gets nothing. Every request goes through it, and a test checks the rule.

My explanation:

### Typed API clients

`npm run gen:api` reads the API's `/openapi.json` (the same description that powers `/docs`) and writes
`src/api/schema.d.ts`: TypeScript types for every endpoint's parameters and answers. Nobody types them
by hand. `apiGet("/api/v1/overview")` then knows the answer has `kpis.revenue: number` and
`kpis.average_order_value: number | null`.

Why it matters: if the backend renames a field, you rerun `gen:api` and `npm run build` lists every
line that used the old name, before any user sees a blank card. The table in `params.ts` is checked the
same way (`satisfies`): listing a parameter the backend doesn't accept is a build error. The one helper
`apiGet` turns HTTP errors into readable messages: 422 → "Invalid filter." plus the API's reason,
503 → "Data is refreshing, try again shortly."

My explanation:

### Charts and accessibility

Recharts draws charts from an array of objects: `<LineChart data={daily_trend}><Line dataKey="sessions"/>`.
Each chart shows **one measure on one axis**. Sessions (~700 a day) and revenue (~$2,400 a day) on one
axis would flatten one of them, so the trend has a "Measure" picker instead. Single-series charts use one
blue; the cohort heatmap uses a light-to-dark blue scale.

Accessibility means everyone can use it, including with a screen reader or only a keyboard:
- Every chart is wrapped in `role="img"` with an `aria-label` that says what it shows (the bar charts list
  their values), and every table has an `aria-label`. Funnel and channels also show the numbers as a table.
- KPI definitions are on an (i) **button**, so they open on keyboard focus too, not only on hover, and
  `aria-describedby` makes a screen reader read them.
- Meaning is never color alone: statuses say "✓ pass" / "⚠ warn"; incomplete cohort cells are hatched
  **and** say "not observable yet", with no number in them, so they can't be read as 0%.
- Loading says `role="status"`, errors `role="alert"`, so screen readers announce them.

My explanation:

### Frontend testing

**Vitest** runs tests (like pytest), **React Testing Library** draws a component into a fake browser page
(jsdom) and lets the test look for text the way a user would:

```tsx
render(<CohortMatrix cells={cells} />);
expect(screen.getAllByTestId("cohort-cell")[2]).toHaveTextContent("not observable yet");
```

Our tests (`npm test`): formatting (USD with 2 decimals, fractions as %, null as "–" and never 0), the
`paramsFor` rule, an incomplete cohort cell never showing a number, `Panel`'s loading / empty / 503 states,
`apiGet` turning 422 / 503 / "API not running" into readable errors (with a fake `fetch`), the date box
never sending a half-typed date, and that the tooltip definitions were copied from the current `metric-definitions.md` version. As in
Phase 4, we broke things on purpose (an old version number) to see the test fail.

Tests don't call the API; the spot-checks (screen = API = SQL) and the Phase 4 pytest suite cover the numbers.

My explanation:

### Check yourself

1. A user picks device = mobile on Overview, then clicks "Products". Which file decides that `device`
   is sent to `/products` but `category` is never sent to `/overview`, and what would the API answer if it was?
2. You go from "All devices" to "mobile" and back to "All devices". Why does the second "All devices" appear
   instantly without a new request?
3. The backend renames `average_order_value` to `aov`. What two commands show you every place in the
   dashboard that must change?
4. Why does an incomplete cohort cell say "not observable yet" instead of showing "0.00%", and how does the
   test catch it if someone breaks that?

## Phase 6: Experiment, Docker, one-command refresh

### Randomization: why an experiment allows "because"

On the other pages we only **watch** what shoppers do (observational data). If email visitors buy more often, we
can't say "email *makes* people buy": maybe loyal customers both read emails and buy a lot. Something else could
explain the difference.

In an **experiment** we decide who gets what, by a **coin flip** per user: heads → `treatment` (new checkout button),
tails → `control` (old button). The coin knows nothing about the users, so loyal and new, mobile and desktop users end
up spread evenly over both groups. The groups are alike in everything except the button. If treatment then converts
more, the button is the only explanation left, apart from luck (and the interval below measures luck). That is
why CommercePulse only makes cause-and-effect claims on the Experiment page.

```python
is_treatment = rng.random(n_users) < 0.5   # generate_experiment.py: one fair coin flip per user
```

Our data is synthetic: the generator *plants* a true effect (10% conversion in control, 12% in treatment), so we can
check that the analysis finds it.

My explanation:

### Conversion per arm

An **arm** is one group (control or treatment). Per arm we count:

- **users** (`n`): users the coin put in that arm,
- **conversions** (`x`): of those, users with at least one purchase *after* being assigned. Someone who buys twice
  counts once, because the coin flip was per user, so the user is what we count,
- **conversion rate**: `p = x / n`.

Default seed: control 969 / 9,965 = **9.72%**, treatment 1,220 / 10,035 = **12.16%**.

My explanation:

### Absolute vs relative lift

- **Absolute lift** = `p_treatment − p_control` = 12.16% − 9.72% = **+2.43 percentage points (pp)**.
  "Percentage points" because it is a difference of two percentages.
- **Relative lift** = absolute lift ÷ `p_control` = 2.43 ÷ 9.72 = **+25%**: treatment converts a quarter better than control.

Both describe the same result. Relative lift sounds bigger, so always report the absolute one too. A +25% lift on a
0.1% rate is tiny in real orders.

My explanation:

### Standard error

If we reran the experiment with 20,000 *new* users, we would get a slightly different lift, just by luck of who
happened to land in which group. The **standard error (SE)** is how much the lift typically wobbles between such reruns:

```
SE = sqrt( p_c × (1 − p_c) / n_c  +  p_t × (1 − p_t) / n_t )
   = sqrt( 0.0972 × 0.9028 / 9965  +  0.1216 × 0.8784 / 10035 )  ≈ 0.0044  (0.44 pp)
```

More users → smaller SE (n is under the line), so big experiments measure more precisely. It is written out in
`mart_experiment_results.sql`, and `test_experiment.py` recomputes it in plain Python from the raw files.

My explanation:

### What a 95% confidence interval does and does not mean

**Interval** = lift ± 1.96 × SE = 2.43 ± 1.96 × 0.44 → **+1.57 pp to +3.30 pp**. (1.96: 95% of a normal "bell curve"
lies within 1.96 standard errors of its middle. This is the "normal approximation", and it works well when each arm
has many conversions and non-conversions.)

What it **does** mean:

- It is the range of true lifts that fit our data. Here everything from about +1.6 to +3.3 pp fits.
- The *method* is right 95% of the time: if we reran the experiment 100 times and built an interval each time,
  about 95 of those intervals would contain the true lift (here the true lift is +2 pp, and it is inside).
- The whole interval is above 0, so "no effect" doesn't fit the data: the button very likely helps. (That is the same
  yes/no answer a p-value below 0.05 would give, which is why we don't report a p-value separately.)

What it does **not** mean:

- **Not** "there is a 95% chance the true lift is between 1.57 and 3.30". The true lift is one fixed number. This
  particular interval either contains it or doesn't; the 95% is about how often the *method* succeeds.
- **Not** that every value inside is equally likely, or that values just outside are impossible.
- **Not** proof that the effect holds for other products, other months or other customers.
- **Not** protection against mistakes in the setup: peeking every day and stopping when it looks good, or a broken
  coin flip, makes the 95% a lie. That's what the next check is for.

My explanation:

### Sample-ratio check

With a fair coin, the two arms should be about 50/50. Not exactly (flip a coin 20,000 times and you won't get
10,000 heads), but close. We measure how far off we are in standard errors:

```
z = (control_users − n/2) / sqrt(n/4) = (9965 − 10000) / sqrt(5000) ≈ −0.49
```

Anything within ±3.29 is normal luck (a bigger gap happens by chance less than 1 time in 1000). A bigger gap is a
**sample-ratio mismatch**: usually a bug, for example treatment users getting lost from the logs. Then the arms are no
longer alike and the results can't be trusted. It is the `experiment_sample_ratio` row in `quality_summary`
(structural, so a mismatch fails `dbt build`). Our split: 49.83% / 50.17%, OK.

My explanation:

### Keeping the two datasets apart

The experiment has its own generator, seed, folder (`data/raw/experiment/`), dbt source and models, and user ids
(`exp_000001` instead of `usr_000001`). Tests prove nothing leaks: a dbt test looks for any user id on both sides,
`reconcile.py` checks that 0 experiment users are in the observational raw file and facts and that the observational
marts still equal the observational raw data, and a pytest scans *every* table with a `user_id` column.

My explanation:

### Docker: images, containers, Dockerfiles

- An **image** is a frozen, ready-to-run box: an operating system (a slim Linux), Python or nginx, our code and
  its packages. Like a `.zip` of a computer that's set up exactly right.
- A **container** is an image that is running, like a program started from that zip. You can start many containers
  from one image, and throwing a container away doesn't change the image.
- A **Dockerfile** is the recipe for an image, one step per line:

```dockerfile
FROM python:3.12.16-slim-trixie        # start from this pinned image (pinned: the same image next year)
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project   # install the exact locked packages
COPY data_pipeline data_pipeline
COPY backend backend
CMD ["uvicorn", "app.main:app", ...]   # what runs when a container starts
```

Docker caches each step: packages are only reinstalled when `pyproject.toml` or `uv.lock` change, not on every code
edit. `frontend/Dockerfile` has two **stages**: a Node image builds the dashboard into plain files, then only those
files are copied into a small nginx image (Node isn't in the final image at all).

My explanation:

### Compose services and volumes

`compose.yaml` describes several containers that work together, and `docker compose up` starts them all:

- `pipeline` runs once (`poe pipeline`: generate → dbt build → reconcile) and exits,
- `api` waits until the pipeline exited **successfully** (`condition: service_completed_successfully`), so it never
  serves a half-built warehouse. Its health check calls `/health/ready`,
- `web` waits until the API is healthy.

A container's own files vanish when it is removed, so the data lives in a **named volume** (`warehouse`): a storage
box Docker manages, which containers plug in at `/app/data`. The pipeline writes into it, and the API mounts it
**read-only** (`:ro`), so even a bug can't change the data. It is a named volume, not a Windows folder (bind mount),
because files shared between Windows and Docker's Linux are slow and can hit file locks. `docker compose down -v`
deletes the volume for a fresh start.

My explanation:

### Reverse proxy

The browser only talks to **one** address, http://localhost:8080 (nginx in the `web` container). nginx hands out the
dashboard files, and every request starting with `/api/` it **forwards** to the `api` container and passes the answer
back. That middleman is a **reverse proxy**. Inside compose's network, `api` is simply the service's name:

```nginx
location /api/ { proxy_pass http://api:8000; }
```

Because the page and the API now come from the same address, the browser's CORS rule (pages may only call other
addresses that allow it) never applies. The Docker build sets `VITE_API_BASE_URL=/`, meaning "same address as the page".

My explanation:

### Check yourself

1. Email visitors convert better than search visitors on the Channels page, and treatment converts better than
   control on the Experiment page. Which of these two lets you say "X *causes* more purchases", and why?
2. A colleague says: "The 95% interval is +1.57 to +3.30 pp, so there's a 95% chance the true lift is in there."
   What is wrong with that sentence, and how would you say it correctly?
3. An experiment ends with 10,600 users in control and 9,400 in treatment. Compute the sample-ratio z (n = 20,000).
   Should you trust its lift? Where in CommercePulse would this show up?
4. You change a line in `backend/app/routes.py` and run `docker compose up`, but the API still behaves the old way.
   What did you forget, and why does the `pipeline` service still produce fresh data every time?

## Phase 7: Portfolio polish

New ideas in this phase, in short:

- **Linter and formatter (ruff).** A linter reads code without running it and points at likely bugs (an unused
  import, `zip()` silently cutting the longer list). A formatter rewrites the layout (spaces, line breaks) so
  everyone's code looks the same. `uv run poe lint` checks both; `uv run poe fmt` fixes what it can.
- **CI (continuous integration).** On every push, GitHub starts two fresh machines (Windows and Ubuntu), installs
  everything from the lock files and runs the whole pipeline and every test. "Works on my machine" becomes "works on
  a clean machine, on two operating systems".
- **Code splitting.** Instead of one big JavaScript file, the dashboard is cut into pieces: React, the chart library,
  and one small file per page that's only downloaded when you open that page.
- **Schema drift check.** `schema.d.ts` (the TypeScript description of the API) is generated from the API code. CI
  generates it again and fails if the result differs from the committed file, so the dashboard can never silently
  disagree with the API.
- **Unit test for a failure.** The dbt test with a 60/40 split proves an alarm goes off when it should. A check that
  has never been seen failing might never fail.

My explanation:

## Project summary

### The whole pipeline in 10 lines

1. A Python generator makes fake shop events (views, carts, checkouts, purchases) from a fixed seed, so every run gives the same files.
2. It writes them as Parquet files plus a `manifest.json` that says how many rows there are and which bad rows were planted on purpose.
3. dbt loads them into one DuckDB file and cleans names and types (staging), keeping the bad rows.
4. Every row gets a label (kept, duplicate, missing id, …); sessions and a strict, in-order funnel are built (intermediate).
5. Clean tables with one row per session, per order and per order item are made (facts).
6. Small summary tables with only addable numbers, per day × device × channel, are made for the API (marts).
7. Tests run during the build: real bugs stop it; planted quirks are counted in `quality_summary` and must match the manifest.
8. `reconcile.py` checks that counts and revenue match from the manifest all the way down to the marts.
9. A read-only FastAPI turns the marts into JSON; a React dashboard shows it, and it never touches the database itself.
10. A separate fake A/B test (own seed, own users, own models) shows lift with a 95% interval; Docker runs everything with one command, and CI tests it on Windows and Linux.

### 10 likely interview questions (short answers)

1. **Why synthetic data, and how do you know your numbers are right?**
   No private data and no cloud account needed, and I know the truth because I planted it. Reconciliation checks
   counts and revenue at every layer against the raw files, and the API tests compare every endpoint with
   independent SQL.
2. **What does "grain" mean, and why does every model document it?**
   What one row stands for (one session, one order, one day × device × channel). If you don't know the grain, you
   double count when you join or sum.
3. **Why can't you add up conversion rates or AOV across days?**
   They are ratios. Adding or averaging daily ratios weights a quiet day the same as a busy one. Sum the counts first
   (orders, revenue), then divide once. Distinct users can't be added across days either: the same person comes back.
4. **What is a strict funnel?**
   A step only counts if it happens after the previous step in the same session. A session that started checkout
   before adding to cart doesn't advance, so the funnel never overstates conversion.
5. **Why are incomplete cohort months shown as "not observable" instead of 0%?**
   0% would claim nobody bought again. The truth is we can't know yet because the month isn't over in the data. Null
   plus a hatched cell is honest.
6. **How do you handle bad data?**
   Keep it, label it, count it. Pipeline bugs (duplicate keys, orphan items) fail the build. Known source quirks are
   `warn` tests, and `quality_summary` must find exactly the planted number of each, or the build fails.
7. **Why is the API read-only, and how do you stop SQL injection?**
   A dashboard only reads, so the API can't write at all: DuckDB is opened `read_only=True` (and the Docker volume
   is read-only). Queries are fixed; user input is validated (unknown params → 422) and passed as bound parameters,
   never pasted into SQL.
8. **What does your 95% confidence interval mean?**
   If we repeated the experiment many times, about 95% of intervals made this way would contain the true lift. It
   is not "95% chance the truth is in this one". Ours is +1.57 to +3.30 pp; it excludes 0 and contains the planted +2.0.
9. **Why can the experiment show cause and effect but the channel table can't?**
   In the experiment a coin flip decided who saw which button, so the groups differ only in the button. Channel
   visitors choose themselves (email subscribers are already fans), so a difference there may come from who they are.
   We also check the split is about 50/50 (sample-ratio check); a lopsided split means the assignment is broken.
10. **What does CI do here, and what would you add next?**
    On every push: lint, the whole pipeline, all tests, the frontend build, a check that the API types are up to
    date, and a Docker build, on Windows and Linux. Next: the GA4 importer into the same raw contract, incremental
    models for bigger data, and deploying the read-only stack.
