
import logging
import os
import struct
from contextlib import contextmanager
from typing import Iterator, Optional

import pyodbc
from azure.identity import DefaultAzureCredential


logger = logging.getLogger(__name__)

# SQL Server ODBC access-token configuration.
SQL_COPT_SS_ACCESS_TOKEN = 1256
SQL_SCOPE = "https://database.windows.net/.default"

# Reuse the credential object across Function invocations.
# DefaultAzureCredential manages access-token caching and renewal.
_credential: Optional[DefaultAzureCredential] = None


def get_credential() -> DefaultAzureCredential:
    """
    Return a reusable Azure credential.

    Local development:
        Uses Azure CLI credentials.

    Azure deployment:
        Uses the Function App's Managed Identity.
    """

    global _credential

    if _credential is None:
        _credential = DefaultAzureCredential(
            exclude_interactive_browser_credential=True
        )

    return _credential


def get_connection_string() -> str:
    """
    Build the Azure SQL ODBC connection string.

    Required environment variables:
        SQL_SERVER
        SQL_DATABASE

    Authentication uses Azure access tokens.
    No SQL username or password is required.
    """

    server = os.getenv("SQL_SERVER")
    database = os.getenv("SQL_DATABASE")

    if not server or not database:
        raise ValueError(
            "SQL_SERVER and SQL_DATABASE environment variables "
            "must be configured."
        )

    return (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        f"SERVER=tcp:{server},1433;"
        f"DATABASE={database};"
        "Encrypt=yes;"
        "TrustServerCertificate=no;"
        "Connection Timeout=30;"
    )


def get_access_token() -> bytes:
    """
    Obtain an Azure SQL access token.

    The ODBC driver expects the token as UTF-16-LE bytes
    preceded by a four-byte length value.
    """

    try:
        credential = get_credential()
        token = credential.get_token(SQL_SCOPE)

        token_bytes = token.token.encode("utf-16-le")

        return struct.pack(
            f"<I{len(token_bytes)}s",
            len(token_bytes),
            token_bytes
        )

    except Exception:
        logger.exception(
            "Failed to acquire Azure SQL access token."
        )
        raise


def create_connection() -> pyodbc.Connection:
    """
    Create an authenticated connection to Azure SQL.
    """

    connection_string = get_connection_string()
    access_token = get_access_token()

    try:
        connection = pyodbc.connect(
            connection_string,
            attrs_before={
                SQL_COPT_SS_ACCESS_TOKEN: access_token
            },
            timeout=30
        )

        logger.info(
            "Successfully connected to Azure SQL Database."
        )

        return connection

    except pyodbc.Error:
        logger.exception(
            "Azure SQL database connection failed."
        )
        raise


@contextmanager
def get_db_connection() -> Iterator[pyodbc.Connection]:
    """
    Provide a database connection and close it automatically.

    If an operation fails, roll back any uncommitted transaction.
    """

    connection = None

    try:
        connection = create_connection()
        yield connection

    except Exception:
        if connection is not None:
            try:
                connection.rollback()
            except pyodbc.Error:
                logger.exception(
                    "Database rollback failed."
                )

        raise

    finally:
        if connection is not None:
            try:
                connection.close()
            except pyodbc.Error:
                logger.exception(
                    "Failed to close Azure SQL connection."
                )


def execute_query(
    query: str,
    params: tuple = (),
    fetch: bool = False
):
    """
    Execute a parameterized SQL query.

    Args:
        query: SQL statement or stored procedure call.
        params: Query parameters.
        fetch:
            True  - return fetched rows.
            False - commit changes and return affected row count.
    """

    with get_db_connection() as connection:
        cursor = connection.cursor()

        try:
            cursor.execute(query, params)

            if fetch:
                return cursor.fetchall()

            connection.commit()

            return cursor.rowcount

        except Exception:
            connection.rollback()

            logger.exception(
                "Database query execution failed."
            )

            raise

        finally:
            cursor.close()
