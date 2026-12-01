# ExportCheck

A pre-load quality check for CSV exports. Give it a known-good file and a new delivery. It identifies missing columns, numeric fields that start receiving text, and increases in blank values before the delivery reaches a warehouse.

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

The [DataMind hackathon project](https://github.com/ZERODAY-2026/Code-Smugglers) loads a marketing dataset into Snowflake. ExportCheck grew out of a question about that workflow: how can an analyst spot a changed supplier export before loading it? The CLI, reporting code, examples, and tests in this directory are a separate implementation. It runs locally using the Python standard library.
