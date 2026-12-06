
from decimal import Decimal, InvalidOperation
import logging

logger = logging.getLogger(__name__)


class StudentNotFoundError(Exception):
    pass


class ConcurrentUpdateError(Exception):
    pass


class InvalidFeeAmountError(Exception):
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

    # Validate the administrator identity.
    if not updated_by or not updated_by.strip():
        raise ValueError("Administrator identity is required.")

    # Validate and normalize the payment amount.
    try:
        amount = Decimal(str(new_paid_amount))
    except (InvalidOperation, ValueError, TypeError):
        raise InvalidFeeAmountError("PaidAmount must be a valid number.")

    if not amount.is_finite() or amount < 0:
        raise InvalidFeeAmountError(
            "PaidAmount must be a finite, non-negative number."
        )

    if amount.as_tuple().exponent < -2:
        raise InvalidFeeAmountError(
            "PaidAmount cannot have more than two decimal places."
        )

    cursor = connection.cursor()

    try:
        # TEMPORARY DIAGNOSTIC: inspect the current database value.
        cursor.execute(
            """
            SELECT
                StudentID,
                sys.fn_varbintohexstr(RowVersion),
                DATALENGTH(RowVersion)
            FROM dbo.Students
            WHERE StudentID = ?
            """,
            (student_id,)
        )

        diagnostic_row = cursor.fetchone()

        logger.warning(
            "ROWVERSION DEBUG | StudentID=%s | Expected=%s | Current=%s | Length=%s",
            student_id,
            expected_row_version.hex(),
            diagnostic_row[1] if diagnostic_row else "STUDENT_NOT_FOUND",
            diagnostic_row[2] if diagnostic_row else None
        )

        # Update only if the supplied RowVersion is still current.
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

        if updated_row is None:
            # Distinguish a missing student from a stale version
            # or an amount greater than the total fee.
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
                "The student fee record changed. Fetch the latest record and retry."
            )

        old_amount = Decimal(str(updated_row.OldPaidAmount))
        saved_amount = Decimal(str(updated_row.NewPaidAmount))
        new_row_version = bytes(updated_row.NewRowVersion)

        # Insert the audit record in the same transaction.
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

        # Commit only after both the update and audit insert succeed.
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
        connection.rollback()
        logger.exception(
            "Fee update transaction failed for StudentID %s",
            student_id
        )
        raise

    finally:
        cursor.close()


def verify_database_admin(connection, email: str, token_roles: list) -> dict:
    """
    Confirm that the verified Entra identity exists in dbo.Administrators
    and has a matching administrator role.
    """

    if not email:
        raise ValueError("Administrator email is required.")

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
                "Administrator is not registered in the fee management system."
            )

        database_role = admin.Role
        allowed_roles = {"FeeAdmin", "SuperAdmin"}

        if database_role not in allowed_roles:
            raise PermissionError("Invalid administrator role.")

        if database_role not in token_roles:
            raise PermissionError(
                "Entra ID role does not match the database administrator role."
            )

        return {
            "admin_id": admin.AdminID,
            "name": admin.Name,
            "email": admin.Email,
            "role": database_role
        }

    finally:
        cursor.close()
