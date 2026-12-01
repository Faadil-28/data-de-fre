# DataMind with ExportCheck

Ask questions about a Snowflake dataset from a React dashboard. FastAPI discovers the table schema, Gemma proposes SQL, SQLGlot checks that the query is read-only and uses allowed tables, and Snowflake returns the rows. ExportCheck compares CSV exports before loading. Open **Sources → Open sample CSV quality report** in the dashboard to see the bundled example without cloud credentials.

## Run DataMind locally

From the repository root using Python 3.12 and Node.js 22:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -m uvicorn backend.main:app --reload
```

In a second terminal:

```sh
cd frontend
npm ci
npm run dev
```

Open [the dashboard](http://localhost:5173) and choose demo sign-in. The browser sign-in is for local demos. The [API docs](http://127.0.0.1:8000/docs) and sample report work without connecting to a warehouse.

For live questions, fill in your Snowflake account, user and warehouse, plus your Google Gen AI API key and an available Gemma model in the backend `.env`. Restart the API after configuration changes. Set `DATAMIND_DATASET=tpch` to query Snowflake's TPC-H SF1 sample data, or keep `bank_marketing` and load the dataset below. The query role needs read access to the selected dataset.

For Bank Marketing, place `bank-full.csv` from the [UCI Bank Marketing dataset](https://archive.ics.uci.edu/dataset/222/bank+marketing) at `datasets/bank/bank-full.csv`. Validate it locally with `python scripts/load_bank_marketing.py --check-only`. To replace the Bank Marketing table, use a loading role with the required schema, stage, table creation and write privileges, then run `python scripts/load_bank_marketing.py`. The loader compares the staged row count to the source before replacing the target rows.

Run `python -m pytest -q` for the backend, loader and CLI tests. Run `npm run build` from `frontend/` for the dashboard production build.

## Try the four-row demo

From this directory with Python 3.12:

```sh
python3 exportcheck.py examples/baseline.csv examples/current.csv --format html > report.html
```

Open `report.html` in a browser. The synthetic campaign export has lost its `region` column, gained an `owner` column, and started sending `pending` in the numeric `contacts` field. Two of its four `channel` values are blank, up from zero. The report flags three issues for review and records the new column as informational.

## Use it in a pipeline

```sh
python3 exportcheck.py examples/baseline.csv examples/current.csv --fail-on-drift
python3 -m unittest -v
```

The first command emits JSON and intentionally exits 1 for the demo. The exit codes are 0 for a completed report, 1 for a review finding when gating is enabled, and 2 for invalid input or arguments. JSON includes row counts and per-column blank and numeric counts for each export. Reports include filenames and column names and omit raw records.

Use `--delimiter ';'` for semicolon-delimited files or `--delimiter '|'` for pipe-delimited files. The default blank-rate threshold is a 10-percentage-point increase. Set it with `--blank-threshold 5`. A header-only current export triggers review. A header-only baseline supports schema comparison but has no values for inferring types or blank rates.

## Design and trade-offs

The tool reads each UTF-8 file once with Python's CSV parser. It keeps counts per column, so memory use depends on header width and the largest CSV record. Quoted delimiters, multiline fields, and UTF-8 BOMs are supported. Column order can change. Duplicate names and inconsistent row widths make comparisons ambiguous and produce input errors.

Numeric drift is inferred only when every nonblank baseline value parses as a finite decimal. Numeric-looking identifiers can therefore trigger review when they acquire a letter prefix. Whitespace-only fields count as blank. Domain-specific sentinels such as `unknown` are ordinary text. These checks measure structural quality and completeness, not the business accuracy of individual records.

## Project background

The React dashboard, FastAPI backend, Gemma planner and original Snowflake workflow come from the [Code-Smugglers DataMind hackathon project](https://github.com/ZERODAY-2026/Code-Smugglers). This version adds the standalone ExportCheck CLI, a dashboard link to its sample report, local CSV validation and a verified-row-count step before replacing warehouse data.
