
import json
import logging
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import azure.functions as func

from shared.db import get_db_connection
from shared.fees import calculate_payment_status

from shared.auth import (
    validate_student_token,
    validate_admin_token,
    AuthenticationError,
    AuthorizationError
)

from admin.service import (
    update_student_paid_amount,
    verify_database_admin,
    StudentNotFoundError,
    ConcurrentUpdateError,
    InvalidFeeAmountError
)


logger = logging.getLogger(__name__)

# Entra authentication is validated inside each protected endpoint.
# API Management will provide the external subscription-key check.
app = func.FunctionApp(
    http_auth_level=func.AuthLevel.ANONYMOUS
)


def json_response(data: dict, status_code: int = 200):
    """Return a JSON HTTP response."""

    return func.HttpResponse(
        body=json.dumps(data),
        status_code=status_code,
        mimetype="application/json"
    )


def get_student_id(req: func.HttpRequest):
    """Validate and return the StudentID from the route."""

    try:
        student_id = int(req.route_params.get("student_id"))

        if student_id <= 0:
            raise ValueError

        return student_id

    except (ValueError, TypeError):
        raise ValueError(
            "StudentID must be a positive integer."
        )


def get_current_ist_date():
    """Return the current date in Indian Standard Time."""

    return datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).date()


# ============================================================
# 1. HEALTH CHECK API
# ============================================================

@app.route(
    route="health",
    methods=["GET"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def health_check(req: func.HttpRequest) -> func.HttpResponse:
    """Check whether the Fee Management API is running."""

    logger.info("Health check endpoint called.")

    return json_response({
        "status": "healthy",
        "service": "fee-management-api"
    })


# ============================================================
# 2. STUDENT FEE STATUS API
# ============================================================

@app.route(
    route="students/{student_id}/fee-status",
    methods=["GET"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def get_student_fee_status(
    req: func.HttpRequest
) -> func.HttpResponse:
    """
    Retrieve fee details only for the authenticated student.

    Requires:
    - Valid Microsoft Entra access token
    - Student application role
    - Matching Entra Object ID in Azure SQL
    """

    # 1. Validate StudentID.
    try:
        student_id = get_student_id(req)

    except ValueError as exc:
        return json_response({"error": str(exc)}, 400)

    # 2. Authenticate the student.
    try:
        identity = validate_student_token(
            req.headers.get("Authorization")
        )

    except AuthenticationError as exc:
        return json_response({"error": str(exc)}, 401)

    except AuthorizationError as exc:
        return json_response({"error": str(exc)}, 403)

    except RuntimeError:
        logger.exception(
            "Student authentication is not configured."
        )

        return json_response({
            "error": "Authentication service is not configured."
        }, 500)

    # 3. Retrieve only the authenticated student's record.
    try:
        query = """
            SELECT
                StudentID,
                Name,
                Course,
                TotalFee,
                PaidAmount,
                Balance,
                DueDate
            FROM dbo.Students
            WHERE StudentID = ?
              AND EntraObjectID = ?
        """

        with get_db_connection() as connection:
            cursor = connection.cursor()

            try:
                cursor.execute(
                    query,
                    (student_id, identity["object_id"])
                )
                student = cursor.fetchone()

            finally:
                cursor.close()

        # Do not reveal whether another student's record exists.
        if student is None:
            return json_response({
                "error": "Student record not found."
            }, 404)

        # 4. Calculate payment status.
        total_fee = Decimal(str(student.TotalFee))
        paid_amount = Decimal(str(student.PaidAmount))
        balance = Decimal(str(student.Balance))

        payment_status = calculate_payment_status(
            total_fee=total_fee,
            paid_amount=paid_amount,
            due_date=student.DueDate,
            current_date=get_current_ist_date()
        )

        # 5. Return the student's fee details.
        response = {
            "student_id": student.StudentID,
            "name": student.Name,
            "course": student.Course,
            "total_fee": float(total_fee),
            "paid_amount": float(paid_amount),
            "balance": float(balance),
            "due_date": student.DueDate.isoformat(),
            "payment_status": payment_status
        }

        logger.info(
            "Student %s retrieved their own fee status.",
            student_id
        )

        return json_response(response)

    except Exception:
        logger.exception(
            "Failed to retrieve fee status for StudentID %s",
            student_id
        )

        return json_response({
            "error": "Unable to retrieve fee details."
        }, 500)


# ============================================================
# 3. ADMINISTRATOR FEE LOOKUP API
# ============================================================

@app.route(
    route="manage/students/{student_id}/fee",
    methods=["GET"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def get_admin_student_fee(
    req: func.HttpRequest
) -> func.HttpResponse:
    """
    Retrieve any student's fee details for an authorized administrator.

    Requires:
    - Valid Microsoft Entra access token
    - FeeAdmin or SuperAdmin role
    - Matching administrator record in Azure SQL
    """

    # 1. Validate StudentID.
    try:
        student_id = get_student_id(req)

    except ValueError as exc:
        return json_response({"error": str(exc)}, 400)

    # 2. Authenticate administrator.
    try:
        identity = validate_admin_token(
            req.headers.get("Authorization")
        )

    except AuthenticationError as exc:
        return json_response({"error": str(exc)}, 401)

    except AuthorizationError as exc:
        return json_response({"error": str(exc)}, 403)

    except RuntimeError:
        logger.exception(
            "Administrator authentication is not configured."
        )

        return json_response({
            "error": "Authentication service is not configured."
        }, 500)

    # 3. Verify administrator in Azure SQL and retrieve fee details.
    try:
        with get_db_connection() as connection:

            admin = verify_database_admin(
                connection=connection,
                email=identity["email"],
                token_roles=identity["roles"]
            )

            cursor = connection.cursor()

            try:
                cursor.execute(
                    """
                    SELECT
                        StudentID,
                        Name,
                        Course,
                        TotalFee,
                        PaidAmount,
                        Balance,
                        DueDate,
                        RowVersion
                    FROM dbo.Students
                    WHERE StudentID = ?
                    """,
                    (student_id,)
                )

                student = cursor.fetchone()

            finally:
                cursor.close()

        if student is None:
            return json_response({
                "error": "Student record not found."
            }, 404)

        total_fee = Decimal(str(student.TotalFee))
        paid_amount = Decimal(str(student.PaidAmount))
        balance = Decimal(str(student.Balance))

        payment_status = calculate_payment_status(
            total_fee=total_fee,
            paid_amount=paid_amount,
            due_date=student.DueDate,
            current_date=get_current_ist_date()
        )

        response = {
            "student_id": student.StudentID,
            "name": student.Name,
            "course": student.Course,
            "total_fee": float(total_fee),
            "paid_amount": float(paid_amount),
            "balance": float(balance),
            "due_date": student.DueDate.isoformat(),
            "payment_status": payment_status,
            "row_version": bytes(student.RowVersion).hex()
        }

        logger.info(
            "Administrator %s retrieved fee details for StudentID %s",
            admin["email"],
            student_id
        )

        return json_response(response)

    except PermissionError as exc:
        return json_response({"error": str(exc)}, 403)

    except Exception:
        logger.exception(
            "Administrator fee lookup failed for StudentID %s",
            student_id
        )

        return json_response({
            "error": "Unable to retrieve student fee details."
        }, 500)


# ============================================================
# 4. ADMINISTRATOR FEE UPDATE API
# ============================================================

@app.route(
    route="fees/students/{student_id}",
    methods=["PUT"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def update_student_fee(
    req: func.HttpRequest
) -> func.HttpResponse:
    """
    Update a student's paid amount.

    Requires:
    - Valid Microsoft Entra access token
    - FeeAdmin or SuperAdmin role
    - Matching administrator record in Azure SQL
    - Current RowVersion for concurrency protection
    """

    # 1. Validate StudentID.
    try:
        student_id = get_student_id(req)

    except ValueError as exc:
        return json_response({"error": str(exc)}, 400)

    # 2. Validate request body.
    try:
        body = req.get_json()

        if not isinstance(body, dict):
            raise ValueError

        if "paid_amount" not in body or "row_version" not in body:
            raise ValueError

        row_version_hex = body["row_version"]

        if not isinstance(row_version_hex, str):
            raise ValueError

        expected_row_version = bytes.fromhex(row_version_hex)

        if len(expected_row_version) != 8:
            raise ValueError

    except (ValueError, TypeError):
        return json_response({
            "error": (
                "Request must contain a valid paid_amount "
                "and an 8-byte row_version in hexadecimal format."
            )
        }, 400)

    # 3. Authenticate administrator.
    try:
        identity = validate_admin_token(
            req.headers.get("Authorization")
        )

    except AuthenticationError as exc:
        return json_response({"error": str(exc)}, 401)

    except AuthorizationError as exc:
        return json_response({"error": str(exc)}, 403)

    except RuntimeError:
        logger.exception(
            "Administrator authentication is not configured."
        )

        return json_response({
            "error": "Authentication service is not configured."
        }, 500)

    # 4. Verify administrator and update fee.
    try:
        with get_db_connection() as connection:

            admin = verify_database_admin(
                connection=connection,
                email=identity["email"],
                token_roles=identity["roles"]
            )

            result = update_student_paid_amount(
                connection=connection,
                student_id=student_id,
                new_paid_amount=body["paid_amount"],
                expected_row_version=expected_row_version,
                updated_by=admin["email"]
            )

        response = {
            "message": "Student fee updated successfully.",
            "student_id": result["student_id"],
            "old_paid_amount": result["old_paid_amount"],
            "new_paid_amount": result["new_paid_amount"],
            "updated_by": admin["email"],
            "row_version": result["row_version"].hex()
        }

        logger.info(
            "Administrator %s updated fees for StudentID %s",
            admin["email"],
            student_id
        )

        return json_response(response)

    except PermissionError as exc:
        return json_response({"error": str(exc)}, 403)

    except StudentNotFoundError as exc:
        return json_response({"error": str(exc)}, 404)

    except (InvalidFeeAmountError, ValueError) as exc:
        return json_response({"error": str(exc)}, 400)

    except ConcurrentUpdateError as exc:
        return json_response({"error": str(exc)}, 409)

    except Exception:
        logger.exception(
            "Administrator fee update failed for StudentID %s",
            student_id
        )

        return json_response({
            "error": "Unable to update student fee."
        }, 500)
