
import json
import os
import sys
import urllib.request
import urllib.error

import jwt
from msal import PublicClientApplication


# ============================================================
# 1. ENTRA ID CONFIGURATION
# ============================================================

tenant_id = os.environ["ENTRA_TENANT_ID"]
client_id = os.environ["ENTRA_CLIENT_ID"]
api_client_id = os.environ["ENTRA_API_CLIENT_ID"]

authority = f"https://login.microsoftonline.com/{tenant_id}"

scopes = [
    f"api://{api_client_id}/access_as_user"
]

BASE_URL = "http://localhost:7071/api"
STUDENT_ID = 1002

# Test modes:
# "invalid"     -> Submit an amount greater than TotalFee
# "valid"       -> Submit a valid amount
# "concurrency" -> Reserved for a separate concurrency test
TEST_MODE = "valid"

# Used only in invalid mode.
INVALID_TEST_AMOUNT = 90000


# ============================================================
# 2. AUTHENTICATE USING MICROSOFT ENTRA ID
# ============================================================

app = PublicClientApplication(
    client_id=client_id,
    authority=authority
)

print("\nStarting administrator authentication...")

result = app.acquire_token_interactive(
    scopes=scopes,
    prompt="select_account"
)

if "access_token" not in result:
    raise RuntimeError(
        result.get("error_description", "Token acquisition failed.")
    )

token = result["access_token"]

print("Access token acquired successfully.")


# ============================================================
# 3. POSTMAN TOKEN-ONLY MODE
# ============================================================

# Set POSTMAN_TOKEN_ONLY=1 in CMD to generate a token
# without calling any API or modifying database records.

if os.getenv("POSTMAN_TOKEN_ONLY") == "1":

    print("\n========== POSTMAN ADMIN ACCESS TOKEN ==========")
    print(token)
    print("================================================")

    print("\nToken generated successfully.")
    print("Copy this token into Postman.")
    print("No API request or database update was performed.")

    sys.exit(0)


# ============================================================
# 4. CHECK ADMINISTRATOR ROLE
# ============================================================

claims = jwt.decode(
    token,
    options={
        "verify_signature": False,
        "verify_exp": False,
        "verify_aud": False,
        "verify_iss": False
    }
)

roles = claims.get("roles", [])

print("\n========== ADMIN TOKEN DIAGNOSTICS ==========")
print("Roles:", roles)
print("Object ID:", claims.get("oid"))
print("Scopes:", claims.get("scp"))
print("=============================================")

if not {"FeeAdmin", "SuperAdmin"}.intersection(roles):
    raise PermissionError(
        "Signed-in account does not have FeeAdmin or SuperAdmin role."
    )


# ============================================================
# 5. HELPER FUNCTION FOR API REQUESTS
# ============================================================

def call_api(url, method="GET", payload=None):
    """Send an authenticated request to the Azure Function API."""

    data = None

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }

    if payload is not None:
        data = json.dumps(payload).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method=method
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            response_body = response.read().decode("utf-8")

            try:
                response_data = json.loads(response_body)
            except json.JSONDecodeError:
                response_data = {"response": response_body}

            return response.status, response_data

    except urllib.error.HTTPError as error:
        response_body = error.read().decode("utf-8")

        try:
            response_data = json.loads(response_body)
        except json.JSONDecodeError:
            response_data = {"error": response_body}

        return error.code, response_data

    except urllib.error.URLError as error:
        raise ConnectionError(
            f"Unable to connect to API: {error.reason}"
        ) from error


# ============================================================
# 6. ADMINISTRATOR FEE LOOKUP
# ============================================================

print("\n========== ADMIN FEE LOOKUP ==========")

lookup_url = (
    f"{BASE_URL}/manage/students/{STUDENT_ID}/fee"
)

status, student = call_api(lookup_url)

print("HTTP Status:", status)
print("Response:", json.dumps(student, indent=4))

if status != 200:
    raise RuntimeError(
        "Administrator fee lookup failed. Update test stopped."
    )

row_version = student.get("row_version")

if not isinstance(row_version, str) or len(row_version) != 16:
    raise ValueError(
        "API did not return a valid 8-byte RowVersion."
    )

bytes.fromhex(row_version)

total_fee = float(student["total_fee"])
current_paid_amount = float(student["paid_amount"])

print("\nCurrent RowVersion:", row_version)


# ============================================================
# 7. PREPARE TEST PAYMENT AMOUNT
# ============================================================

print("\n========== ADMIN FEE UPDATE TEST ==========")

print("StudentID:", STUDENT_ID)
print("Total Fee:", total_fee)
print("Current PaidAmount:", current_paid_amount)

if TEST_MODE == "invalid":

    new_paid_amount = INVALID_TEST_AMOUNT

    print("\nTest Mode: INVALID PAYMENT")
    print("Testing amount:", new_paid_amount)

    if new_paid_amount <= total_fee:
        raise ValueError(
            "Invalid test configuration: amount must exceed TotalFee."
        )

elif TEST_MODE == "valid":

    new_paid_amount = float(
        input("\nEnter a valid new cumulative PaidAmount: ").strip()
    )

    if new_paid_amount < 0 or new_paid_amount > total_fee:
        raise ValueError(
            "Enter an amount between zero and TotalFee."
        )

elif TEST_MODE == "concurrency":

    raise NotImplementedError(
        "Concurrency testing will use a separate controlled test."
    )

else:

    raise ValueError(f"Unknown TEST_MODE: {TEST_MODE}")


payload = {
    "paid_amount": new_paid_amount,
    "row_version": row_version
}


# ============================================================
# 8. SEND PUT REQUEST
# ============================================================

update_url = (
    f"{BASE_URL}/fees/students/{STUDENT_ID}"
)

status, response = call_api(
    update_url,
    method="PUT",
    payload=payload
)

print("\n========== ADMIN UPDATE RESPONSE ==========")
print("HTTP Status:", status)
print("Response:", json.dumps(response, indent=4))
print("===========================================")


# ============================================================
# 9. EVALUATE TEST RESULT
# ============================================================

if TEST_MODE == "invalid":

    if (
        status == 400
        and response.get("error") == "PaidAmount cannot exceed TotalFee."
    ):
        print("\nPASS: Invalid payment amount was correctly rejected.")

    else:
        print("\nFAIL: Invalid payment validation did not behave as expected.")

elif TEST_MODE == "valid":

    if status == 200:
        print("\nPASS: Administrator fee update succeeded.")

    else:
        print("\nFAIL: Valid administrator fee update was rejected.")
        print("Check the API response above.")
