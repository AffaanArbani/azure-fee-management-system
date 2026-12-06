
import logging
import os
import struct
from contextlib import contextmanager

import pyodbc
from azure.identity import DefaultAzureCredential


logger = logging.getLogger(__name__)

SQL_COPT_SS_ACCESS_TOKEN = 1256
SQL_SCOPE = "https://database.windows.net/.default"


def get_connection_string() -> str:
    """
    Build the Azure SQL ODBC connection string.

    Required environment variables:
    SQL_SERVER
    SQL_DATABASE

    Authentication is handled through Azure access tokens,
    not database usernames or passwords.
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

    Local development:
        Uses Azure CLI credentials through DefaultAzureCredential.

    Azure deployment:
        Uses Managed Identity when configured.
    """

    try:
        credential = DefaultAzureCredential(
            exclude_interactive_browser_credential=True
        )

        token = credential.get_token(SQL_SCOPE)

        # SQL Server ODBC expects the access token as UTF-16-LE
        # with a 4-byte length prefix.
        token_bytes = token.token.encode("utf-16-le")

        return struct.pack(
            f"<I{len(token_bytes)}s",
            len(token_bytes),
            token_bytes
        )

    except Exception:
        logger.exception("Failed to acquire Azure SQL access token.")
        raise


def create_connection():
    """
    Create and return an authenticated Azure SQL connection.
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

        logger.info("Successfully connected to Azure SQL Database.")

        return connection

    except pyodbc.Error:
        logger.exception("Azure SQL database connection failed.")
        raise


@contextmanager
def get_db_connection():
    """
    Context manager for safe database connection handling.

    Automatically closes the connection after use.
    """

    connection = None

    try:
        connection = create_connection()
        yield connection

    finally:
        if connection is not None:
            connection.close()


def execute_query(query: str, params: tuple = (), fetch: bool = False):
    """
    Execute a parameterized SQL query.

    Args:
        query: SQL statement or stored procedure call.
        params: Query parameters.
        fetch: True to return rows, False to commit changes.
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
            logger.exception("Database query execution failed.")
            raise

        finally:
            cursor.close()
