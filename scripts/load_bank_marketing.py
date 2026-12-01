"""Load the UCI Bank Marketing CSV into a Snowflake table.

This script copies source CSV values into Snowflake. It does not calculate
answers locally and does not generate or modify dataset values.
"""

import argparse
import csv
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = (
    PROJECT_ROOT
    / "datasets"
    / "bank"
    / "bank-full.csv"
)
TARGET_TABLE = "BANK_MARKETING"

EXPECTED_COLUMNS = [
    "age",
    "job",
    "marital",
    "education",
    "default",
    "balance",
    "housing",
    "loan",
    "contact",
    "day",
    "month",
    "duration",
    "campaign",
    "pdays",
    "previous",
    "poutcome",
    "y",
]


def quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def qualified_name(database: str, schema: str, table: str) -> str:
    return ".".join(
        quote_identifier(value)
        for value in (database, schema, table)
    )


def validate_source_file(path: Path = CSV_PATH) -> int:
    if not path.is_file():
        raise FileNotFoundError(f"Dataset file not found: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, delimiter=";", strict=True)
        header = next(reader, None)
        if header != EXPECTED_COLUMNS:
            raise ValueError(
                "Unexpected Bank Marketing header. "
                f"Expected {EXPECTED_COLUMNS}, received {header}."
            )
        count = 0
        for row in reader:
            if len(row) != len(EXPECTED_COLUMNS):
                raise ValueError(f"Line {reader.line_num}: expected {len(EXPECTED_COLUMNS)} fields, got {len(row)}.")
            count += 1
        if not count:
            raise ValueError("The export has a header but no data rows.")
        return count


def get_connection():
    import snowflake.connector

    connection_options = {
        "account": os.environ["SNOWFLAKE_ACCOUNT"],
        "user": os.environ["SNOWFLAKE_USER"],
        "warehouse": os.environ["SNOWFLAKE_WAREHOUSE"],
        "database": os.getenv("SNOWFLAKE_DATABASE", os.getenv("DATAMIND_DATABASE", "DATAMIND")),
        "schema": os.getenv("SNOWFLAKE_SCHEMA", os.getenv("DATAMIND_SCHEMA", "BANK_MARKETING")),
        "authenticator": os.getenv(
            "SNOWFLAKE_AUTHENTICATOR",
            "OAUTH_AUTHORIZATION_CODE",
        ),
    }

    if os.getenv("SNOWFLAKE_ROLE"):
        connection_options["role"] = os.environ["SNOWFLAKE_ROLE"]

    return snowflake.connector.connect(
        **connection_options,
    )


def load_dataset() -> None:
    from dotenv import load_dotenv

    row_count = validate_source_file()
    load_dotenv(PROJECT_ROOT / ".env")
    target_database = os.getenv("DATAMIND_DATABASE", "DATAMIND")
    target_schema = os.getenv("DATAMIND_SCHEMA", "BANK_MARKETING")
    connection = get_connection()
    database_sql = quote_identifier(target_database)
    schema_sql = quote_identifier(target_schema)
    table_sql = qualified_name(
        target_database,
        target_schema,
        TARGET_TABLE,
    )
    stage_sql = qualified_name(
        target_database,
        target_schema,
        f"{TARGET_TABLE}_IMPORT_STAGE",
    )
    incoming_sql = qualified_name(target_database, target_schema, f"{TARGET_TABLE}_INCOMING")
    file_uri = f"file://{CSV_PATH.resolve().as_posix()}"

    try:
        with connection.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS {database_sql}")
            cursor.execute(
                f"CREATE SCHEMA IF NOT EXISTS {database_sql}.{schema_sql}"
            )
            cursor.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {table_sql} (
                    age NUMBER,
                    job VARCHAR,
                    marital VARCHAR,
                    education VARCHAR,
                    default_value VARCHAR,
                    balance NUMBER,
                    housing VARCHAR,
                    loan VARCHAR,
                    contact VARCHAR,
                    day NUMBER,
                    month VARCHAR,
                    duration NUMBER,
                    campaign NUMBER,
                    pdays NUMBER,
                    previous NUMBER,
                    poutcome VARCHAR,
                    y VARCHAR
                )
                """
            )
            cursor.execute(f"CREATE TEMP TABLE {incoming_sql} LIKE {table_sql}")
            cursor.execute(f"CREATE TEMP STAGE {stage_sql}")
            cursor.execute(
                f"PUT '{file_uri}' @{stage_sql} OVERWRITE = TRUE"
            )
            cursor.execute(
                f"""
                COPY INTO {incoming_sql}
                FROM @{stage_sql}
                FILE_FORMAT = (
                    TYPE = CSV
                    FIELD_DELIMITER = ';'
                    FIELD_OPTIONALLY_ENCLOSED_BY = '"'
                    SKIP_HEADER = 1
                    ERROR_ON_COLUMN_COUNT_MISMATCH = TRUE
                )
                ON_ERROR = 'ABORT_STATEMENT'
                """
            )
            cursor.execute(f"SELECT COUNT(*) FROM {incoming_sql}")
            loaded_count = cursor.fetchone()[0]
            if loaded_count != row_count:
                raise RuntimeError(
                    f"Snowflake loaded {loaded_count} rows, expected {row_count}."
                )
            cursor.execute(f"INSERT OVERWRITE INTO {table_sql} SELECT * FROM {incoming_sql}")
        print(
            f"Loaded {loaded_count} source rows into "
            f"{target_database}.{target_schema}.{TARGET_TABLE}."
        )
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true", help="validate the source locally and exit")
    args = parser.parse_args()
    if args.check_only:
        try:
            print(f"Validated {validate_source_file():,} rows and {len(EXPECTED_COLUMNS)} columns.")
        except (ValueError, OSError, csv.Error) as error:
            parser.exit(2, f"Invalid source: {error}\n")
    else:
        load_dataset()
