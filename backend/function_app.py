
import azure.functions as func
import logging
import json

from datetime import datetime
from zoneinfo import ZoneInfo
from decimal import Decimal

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


# Main Azure Functions application.
app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)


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

    logging.info("Health check endpoint was called.")

    response = {
        "status": "healthy",
        "service": "fee-management-api"
    }

    return func.HttpResponse(
        body=json.dumps(response),
        status_code=200,
        mimetype="application/json"
    )


# ============================================================
# 2. STUDENT FEE STATUS API
# ============================================================

@app.route(
    route="students/{student_id}/fee-status",
    methods=["GET"],
    auth_level=func.AuthLevel.ANONYMOUS
)

def get_student_fee_status(req: func.HttpRequest) -> func.HttpResponse:
    """
    Retrieve fee details only for the authenticated student.

    Requires:
    - Valid Microsoft Entra access token
    - Student application role
    - Matching Entra Object ID in Azure SQL
    """

    # 1. Validate StudentID.
    try:
        student_id = int(req.route_params.get("student_id"))

        if student_id <= 0:
            raise ValueError

    except (ValueError, TypeError):
        return func.HttpResponse(
            json.dumps({
                "error": "StudentID must be a positive integer."
            }),
            status_code=400,
            mimetype="application/json"
        )

    # 2. Authenticate the student.
    try:
        auth_header = req.headers.get("Authorization")
        identity = validate_student_token(auth_header)

    except AuthenticationError as exc:
        return func.HttpResponse(
            json.dumps({"error": str(exc)}),
            status_code=401,
            mimetype="application/json"
        )

    except AuthorizationError as exc:
        return func.HttpResponse(
            json.dumps({"error": str(exc)}),
            status_code=403,
            mimetype="application/json"
        )

    except RuntimeError:
        logging.exception("Student authentication is not configured.")

        return func.HttpResponse(
            json.dumps({
                "error": "Authentication service is not configured."
            }),
            status_code=500,
            mimetype="application/json"
        )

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

        # Return the same response for a missing record and an
        # ownership mismatch to avoid exposing other student IDs.
        if student is None:
            return func.HttpResponse(
                json.dumps({
                    "error": "Student record not found."
                }),
                status_code=404,
                mimetype="application/json"
            )

        # 4. Calculate payment status.
        total_fee = Decimal(str(student.TotalFee))
        paid_amount = Decimal(str(student.PaidAmount))

        current_date = datetime.now(
            ZoneInfo("Asia/Kolkata")
        ).date()

        payment_status = calculate_payment_status(
            total_fee=total_fee,
            paid_amount=paid_amount,
            due_date=student.DueDate,
            current_date=current_date
        )

        # 5. Return the authenticated student's fee details.
        response = {
            "student_id": student.StudentID,
            "name": student.Name,
            "course": student.Course,
            "total_fee": float(total_fee),
            "paid_amount": float(paid_amount),
            "balance": float(Decimal(str(student.Balance))),
            "due_date": student.DueDate.isoformat(),
            "payment_status": payment_status
        }

        logging.info(
            "Student %s retrieved their own fee status.",
            student_id
        )

        return func.HttpResponse(
            body=json.dumps(response),
            status_code=200,
            mimetype="application/json"
        )

    except Exception:
        logging.exception(
            "Failed to retrieve fee status for StudentID %s",
            student_id
        )

        return func.HttpResponse(
            json.dumps({
                "error": "Unable to retrieve fee details."
            }),
            status_code=500,
            mimetype="application/json"
        )



# ============================================================
# 3. ADMINISTRATOR FEE UPDATE API
# ============================================================

@app.route(
    route="fees/students/{student_id}",
    methods=["PUT"],
    auth_level=func.AuthLevel.ANONYMOUS
)
def update_student_fee(req: func.HttpRequest) -> func.HttpResponse:
    """
    Update a student's paid amount.

    Requires:
    - Valid Microsoft Entra ID access token
    - FeeAdmin or SuperAdmin role
    - Matching administrator record in Azure SQL
    - Current RowVersion for concurrency protection
    """

    # 1. Validate StudentID.
    try:
        student_id = int(req.route_params.get("student_id"))

        if student_id <= 0:
            raise ValueError

    except (ValueError, TypeError):
        return func.HttpResponse(
            json.dumps({
                "error": "StudentID must be a positive integer."
            }),
            status_code=400,
            mimetype="application/json"
        )

    # 2. Parse and validate the request body.
    try:
        body = req.get_json()

        if not isinstance(body, dict):
            raise ValueError

        if not all(
            key in body
            for key in ("paid_amount", "row_version")
        ):
            raise ValueError

        row_version_hex = body["row_version"]

        if not isinstance(row_version_hex, str):
            raise ValueError

        expected_row_version = bytes.fromhex(row_version_hex)

        if len(expected_row_version) != 8:
            raise ValueError

    except (ValueError, TypeError):
        return func.HttpResponse(
            json.dumps({
                "error": (
                    "Request must contain a valid paid_amount "
                    "and an 8-byte row_version in hexadecimal format."
                )
            }),
            status_code=400,
            mimetype="application/json"
        )

    # 3. Authenticate administrator using Microsoft Entra ID.
    try:
        auth_header = req.headers.get("Authorization")

        identity = validate_admin_token(auth_header)

    except AuthenticationError as exc:
        return func.HttpResponse(
            json.dumps({"error": str(exc)}),
            status_code=401,
            mimetype="application/json"
        )

    except AuthorizationError as exc:
        return func.HttpResponse(
            json.dumps({"error": str(exc)}),
            status_code=403,
            mimetype="application/json"
        )

    except RuntimeError:
        logging.exception(
            "Administrator authentication is not configured."
        )

        return func.HttpResponse(
            json.dumps({
                "error": "Authentication service is not configured."
            }),
            status_code=500,
            mimetype="application/json"
        )

    # 4. Verify administrator in Azure SQL and update the fee.
    try:
        with get_db_connection() as connection:

            # Confirm that the verified Entra identity is registered
            # as an administrator in our application database.
            admin = verify_database_admin(
                connection=connection,
                email=identity["email"],
                token_roles=identity["roles"]
            )

            # Update PaidAmount and insert audit record atomically.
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

        logging.info(
            "Administrator %s updated fees for StudentID %s",
            admin["email"],
            student_id
        )

        return func.HttpResponse(
            body=json.dumps(response),
            status_code=200,
            mimetype="application/json"
        )

    except PermissionError as exc:
        return func.HttpResponse(
            json.dumps({"error": str(exc)}),
            status_code=403,
            mimetype="application/json"
        )

    except StudentNotFoundError as exc:
        return func.HttpResponse(
            json.dumps({"error": str(exc)}),
            status_code=404,
            mimetype="application/json"
        )

    except (InvalidFeeAmountError, ValueError) as exc:
        return func.HttpResponse(
            json.dumps({"error": str(exc)}),
            status_code=400,
            mimetype="application/json"
        )

    except ConcurrentUpdateError as exc:
        return func.HttpResponse(
            json.dumps({"error": str(exc)}),
            status_code=409,
            mimetype="application/json"
        )

    except Exception:
        logging.exception(
            "Administrator fee update failed for StudentID %s",
            student_id
        )

        return func.HttpResponse(
            json.dumps({
                "error": "Unable to update student fee."
            }),
            status_code=500,
            mimetype="application/json"
        )
