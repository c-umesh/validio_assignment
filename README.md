# SQL Query Log → Validio Lineage (prototype)

Customer X runs an on-prem **Teradata** warehouse that Validio has no connector for, but can share **SQL query logs**.
This prototype reads a query log, extracts **table-level lineage** (which tables feed which table) and sends it to
Validio's **OpenLineage endpoint** (`POST /openlineage/v1/lineage`). The upload goes to a **mock** of that endpoint.

**Run:** `uv run main.py` (uv installs Python and the pinned `sqlglot` from `uv.lock`).
Without uv: `pip install -r requirements.txt`, then `python main.py`.
Input file is set in `main.py`: `data/query_log.sql` (the assignment's sample, default) or
`data/test_extended_query_log.sql` (extra cases: MERGE, `SELECT *`, a broken statement, two temp tables, a plain SELECT).

## Architecture (prototype)

![Prototype architecture](docs/arch_prototype.png)

## How it works

1. **Read** (`reader.py`): read the file, split on `;`, drop `--` comment lines (so a macro call starts with `EXEC`), return a list of statements.
2. **Parse and extract lineage** (`main.py`, `lineage.py`), per statement:
   - `EXEC` / `EXECUTE` / `CALL` → reported and skipped: without the macro or procedure definition, its source and target tables can't be determined (and sqlglot can't parse these lines).
   - `sqlglot.parse_one(sql, read="teradata")` builds a parse tree. Parse errors are reported and skipped; the run continues.
   - Only write statements (CTAS, INSERT, UPDATE, MERGE) give lineage. sqlglot does not label source or target: the
     **target** is found by its position (`tree.this`, or one level deeper when an INSERT lists its columns), and
     **every other table** in the statement is a source.
   - **Volatile tables:** a `CREATE VOLATILE TABLE` is not sent; its sources are remembered. When a later statement
     reads it, it is replaced by those real sources. Result: `raw.collateral_feed → gold.risk_report_daily`, not a
     temp table that doesn't exist outside the session.
3. **Deduplicate** (`main.py`): identical (target, sources) entries are kept once; logs repeat the same jobs.
4. **Build events** (`build_and_upload_api.py`): one OpenLineage `COMPLETE` event per entry: sources in `inputs`,
   target in `outputs`, namespace `teradata://…`, job name `sql_job_N`.
5. **Send** (`build_and_upload_api.py`): one request per event. 429 and 5xx are retried with backoff (1s, 2s, max
   3 attempts); 400/401/403/404 fail fast. The run ends with a summary of events sent and failed.

## Assumptions → what the code does

| Assumption | What the code does |
|---|---|
| Dialect suggest that it is in **Teradata** (`SEL`, `INS`, `MULTISET VOLATILE`, `QUALIFY`, `EXEC`) based on keywords | Parses with sqlglot's Teradata dialect |
| Log is a **one-off export**, plain SQL separated by `;`, as in the sample | Reader splits on `;` |
| Export is **moderate in size** | Reads the whole file at once |
| sqls in log are full and complete | code process sqls as full complete statement |
| the file lists sql statements in the order they ran | code process sqls from top to bottom |
| every statement in the log actually ran successfully | code does not check any status of sqls |
| all statements in the file belong to the same session. | there's one temp_tables dictionary for the whole file |
| Tables are written with their database (database.table), as in the sample; Validio ignores names without a database  |table names are sent as is . if database name is missing ,it will sent table name only without database|
| **Table-level** lineage is enough for v1 (no data dictionary provided) | Only tables are extracted |
| **No Validio credentials** available | Events go to a mock returning 200 / 429 / 500, or 400 for a missing required field |

## Key decisions

- **sqlglot** instead of a writing custom parser: sqlglot supports Teradata; 
- **Volatile tables are replaced by their sources**, as volatile tables are available while executing in memory. having as part lineage give incorrect tables.Ignoring completely will also give wrong lineage.
- **Macros/procedures are reported that it is skipped**: to derive lineage defination is required for the macro/procedure . Also sqlglot is not able to process procedure and macro
- **One bad statement does not stops the run**: errors are logged/printed  per statement; 
- **One event per request**, as described in Validio's docs in example event (https://docs.validio.io/docs/integrations/openlineage#how-datasets-map-to-catalog-assets), sent one after another.
- **Retry with exponential backoff** on 429 and 5xx (1s, 2s, max 3 attempts), fail fast on other 4xx: standard practice for any API call.
- **OpenLineage instead of GraphQL `lineageEdgeCreate`**: OpenLineage is chosen as one event has all sources and target for each SQL , as compare to GraphOL where it would have seperate call for each source table.

## Limitations
- The real log will be messier and complex as compared to sample. I have not handled scenarios for example like CTE, views ,dynamic sqls
- No column-level lineage (needs table/column metadata, e.g. for `SELECT *`).
- Splitting on `;` breaks if a `;` appears inside a text value.

## Open questions for the customer

1. How is the query log produced and exported? Does it includes sessionID and status of SQL?
2. Is the full SQL text logged, or truncated?
3. How large is the log export, and which period does it cover?
4. Can we get the **macro/procedure definitions** behind `EXEC` calls?
5. One-off import, or keep lineage up to date?
6. Is table-level enough, or column-level lineage is also required?
7. Where should the tool run: on a server inside your network, or on our side?
   - If inside your network: can that server connect out to Validio over HTTPS,
     and who on your side will create and store the API key?
   - If on our side: how would the log export be shared with us securely?

## What I would do next

- **Large log:** read the file piece by piece instead of all at once.
- **Incremental:** scheduled job reading new queries since the last run (+ small overlap for sessions crossing runs); re-sending is safe.
- **Real Validio API:** replace the mock with a real call using an API key
- **Verification:** check in Validio's Catalog that the expected lineage exists, since the endpoint returns 200 even for events it doesn't process.
- **Monitoring:** counts per run (statements, lineage entries, macros, failures, events sent/failed) and alerts.
- **Testing:** turn the cases in `test_extended_query_log.sql` into automated tests, so defects from code changes are caught early

Repository: https://github.com/c-umesh/validio_assignment
