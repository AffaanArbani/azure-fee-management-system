
from decimal import Decimal, InvalidOperation
import logging

logger = logging.getLogger(__name__)


class StudentNotFoundError(Exception):
    """Raised when the requested student does not exist."""
    pass


class ConcurrentUpdateError(Exception):
    """Raised when the student record has changed since it was read."""
    pass


class InvalidFeeAmountError(Exception):
    """Raised when the payment amount is invalid."""
    pass


def update_student_paid_amount(
    connection,
    student_id: int,
    new_paid_amount,
    expected_row_version: bytes,
    updated_by: str
) -> dict:
    """
    Update a student's paid amount and write an audit record.

    Both operations execute inside one database transaction.
    RowVersion prevents stale administrator updates.
    """

    # 1. Validate the administrator identity.
    if not updated_by or not updated_by.strip():
        raise ValueError("Administrator identity is required.")

    # 2. Validate the student ID.
    if not isinstance(student_id, int) or student_id <= 0:
        raise ValueError("StudentID must be a positive integer.")

    # 3. Validate the RowVersion.
    if (
        not isinstance(expected_row_version, bytes)
        or len(expected_row_version) != 8
    ):
        raise ValueError("A valid 8-byte RowVersion is required.")

    # 4. Validate and normalize the payment amount.
    try:
        amount = Decimal(str(new_paid_amount))
    except (InvalidOperation, ValueError, TypeError):
        raise InvalidFeeAmountError(
            "PaidAmount must be a valid number."
        )

    if not amount.is_finite() or amount < 0:
        raise InvalidFeeAmountError(
            "PaidAmount must be a finite, non-negative number."
        )

    # Allow trailing zeros, but reject more than two
    # meaningful decimal places.
    try:
        if amount != amount.quantize(Decimal("0.01")):
            raise InvalidFeeAmountError(
                "PaidAmount cannot have more than two decimal places."
            )
    except InvalidOperation:
        raise InvalidFeeAmountError(
            "PaidAmount is outside the supported numeric range."
        )

    cursor = connection.cursor()

    try:
        # 5. Update only if the supplied RowVersion is current.
        update_query = """
            UPDATE dbo.Students
            SET PaidAmount = ?
            OUTPUT
                deleted.PaidAmount AS OldPaidAmount,
                inserted.PaidAmount AS NewPaidAmount,
                inserted.RowVersion AS NewRowVersion
            WHERE StudentID = ?
              AND RowVersion = ?
              AND ? <= TotalFee;
        """

        cursor.execute(
            update_query,
            (
                amount,
                student_id,
                expected_row_version,
                amount
            )
        )

        updated_row = cursor.fetchone()

        # 6. Handle missing students, invalid amounts
        # and concurrent updates.
        if updated_row is None:

            cursor.execute(
                """
                SELECT StudentID, RowVersion, TotalFee
                FROM dbo.Students
                WHERE StudentID = ?
                """,
                (student_id,)
            )

            current_row = cursor.fetchone()

            if current_row is None:
                raise StudentNotFoundError("Student not found.")

            if amount > Decimal(str(current_row.TotalFee)):
                raise InvalidFeeAmountError(
                    "PaidAmount cannot exceed TotalFee."
                )

            raise ConcurrentUpdateError(
                "The student fee record changed. "
                "Fetch the latest record and retry."
            )

        # 7. Read the old and new payment values.
        old_amount = Decimal(str(updated_row.OldPaidAmount))
        saved_amount = Decimal(str(updated_row.NewPaidAmount))
        new_row_version = bytes(updated_row.NewRowVersion)

        # 8. Insert the audit record.
        cursor.execute(
            """
            INSERT INTO dbo.FeeAuditLog
            (
                StudentID,
                OldPaidAmount,
                NewPaidAmount,
                UpdatedBy
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                student_id,
                old_amount,
                saved_amount,
                updated_by.strip()
            )
        )

        # 9. Commit both operations together.
        connection.commit()

        logger.info(
            "Fee updated for StudentID %s by administrator %s",
            student_id,
            updated_by
        )

        return {
            "student_id": student_id,
            "old_paid_amount": float(old_amount),
            "new_paid_amount": float(saved_amount),
            "row_version": new_row_version
        }

    except Exception:
        # Roll back the fee update if any operation fails.
        connection.rollback()

        logger.exception(
            "Fee update transaction failed for StudentID %s",
            student_id
        )

        raise

    finally:
        cursor.close()


def verify_database_admin(
    connection,
    email: str,
    token_roles: list
) -> dict:
    """
    Verify that the Entra-authenticated user exists in
    dbo.Administrators and has a matching administrator role.
    """

    # 1. Validate the administrator identity.
    if not email or not email.strip():
        raise ValueError("Administrator email is required.")

    if not isinstance(token_roles, list):
        raise PermissionError("Invalid administrator roles.")

    # 2. Find the administrator in Azure SQL.
    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            SELECT AdminID, Name, Email, Role
            FROM dbo.Administrators
            WHERE LOWER(Email) = ?
            """,
            (email.strip().lower(),)
        )

        admin = cursor.fetchone()

        if admin is None:
            raise PermissionError(
                "Administrator is not registered "
                "in the fee management system."
            )

        # 3. Check the database administrator role.
        database_role = admin.Role

        allowed_roles = {"FeeAdmin", "SuperAdmin"}

        if database_role not in allowed_roles:
            raise PermissionError(
                "Invalid administrator role."
            )

        # 4. Ensure the Entra role matches the database role.
        if database_role not in token_roles:
            raise PermissionError(
                "Entra ID role does not match "
                "the database administrator role."
            )

        return {
            "admin_id": admin.AdminID,
            "name": admin.Name,
            "email": admin.Email,
            "role": database_role
        }

    finally:
        cursor.close()
