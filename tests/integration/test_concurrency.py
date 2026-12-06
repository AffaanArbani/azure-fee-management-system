
import json
import os
import urllib.request
import urllib.error

import jwt
from msal import PublicClientApplication


# ============================================================
# 1. CONFIGURATION
# ============================================================

tenant_id = os.environ["ENTRA_TENANT_ID"]
client_id = os.environ["ENTRA_CLIENT_ID"]
api_client_id = os.environ["ENTRA_API_CLIENT_ID"]

authority = f"https://login.microsoftonline.com/{tenant_id}"
scopes = [f"api://{api_client_id}/access_as_user"]

BASE_URL = "http://localhost:7071/api"
STUDENT_ID = 1002

ADMIN_A_AMOUNT = 60000
ADMIN_B_AMOUNT = 65000


# ============================================================
# 2. ADMINISTRATOR AUTHENTICATION
# ============================================================

app = PublicClientApplication(
    client_id=client_id,
    authority=authority
)

print("\nSigning in as administrator...")

result = app.acquire_token_interactive(
    scopes=scopes,
    prompt="select_account"
)

if "access_token" not in result:
    raise RuntimeError(
        result.get("error_description", "Token acquisition failed.")
    )

token = result["access_token"]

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

print("Administrator roles:", roles)

if not {"FeeAdmin", "SuperAdmin"}.intersection(roles):
    raise PermissionError("Administrator role required.")


# ============================================================
# 3. API HELPER
# ============================================================

def call_api(url, method="GET", payload=None):

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }

    data = None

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
            body = response.read().decode("utf-8")
            return response.status, json.loads(body)

    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8")

        try:
            response_data = json.loads(body)
        except json.JSONDecodeError:
            response_data = {"error": body}

        return error.code, response_data

    except urllib.error.URLError as error:
        raise ConnectionError(
            f"Unable to connect to API: {error.reason}"
        ) from error


# ============================================================
# 4. SIMULATE TWO ADMINISTRATORS READING THE SAME RECORD
# ============================================================

lookup_url = (
    f"{BASE_URL}/manage/students/{STUDENT_ID}/fee"
)

print("\n========== ADMIN A READ ==========")

status_a, student_a = call_api(lookup_url)

print("HTTP Status:", status_a)
print(json.dumps(student_a, indent=4))

if status_a != 200:
    raise RuntimeError("Admin A could not retrieve the record.")

print("\n========== ADMIN B READ ==========")

status_b, student_b = call_api(lookup_url)

print("HTTP Status:", status_b)
print(json.dumps(student_b, indent=4))

if status_b != 200:
    raise RuntimeError("Admin B could not retrieve the record.")


row_version_a = student_a.get("row_version")
row_version_b = student_b.get("row_version")

if not row_version_a or not row_version_b:
    raise ValueError("RowVersion missing from API response.")

if row_version_a != row_version_b:
    raise RuntimeError(
        "The records already have different RowVersions. "
        "Stop and investigate before updating."
    )

original_paid_amount = student_a["paid_amount"]

print("\nBoth administrators read the same RowVersion:")
print("Admin A:", row_version_a)
print("Admin B:", row_version_b)
print("Original PaidAmount:", original_paid_amount)


# ============================================================
# 5. ADMIN A UPDATES FIRST
# ============================================================

update_url = (
    f"{BASE_URL}/fees/students/{STUDENT_ID}"
)

print("\n========== ADMIN A UPDATE ==========")

status_a, response_a = call_api(
    update_url,
    method="PUT",
    payload={
        "paid_amount": ADMIN_A_AMOUNT,
        "row_version": row_version_a
    }
)

print("HTTP Status:", status_a)
print(json.dumps(response_a, indent=4))

if status_a != 200:
    raise RuntimeError(
        "Admin A update failed. Admin B update was not attempted."
    )

print("\nAdmin A update succeeded.")


# ============================================================
# 6. ADMIN B USES THE STALE ROWVERSION
# ============================================================

print("\n========== ADMIN B STALE UPDATE ==========")

status_b, response_b = call_api(
    update_url,
    method="PUT",
    payload={
        "paid_amount": ADMIN_B_AMOUNT,
        "row_version": row_version_b
    }
)

print("HTTP Status:", status_b)
print(json.dumps(response_b, indent=4))


# ============================================================
# 7. EVALUATE CONCURRENCY RESULT
# ============================================================

if status_b == 409:
    print(
        "\nPASS: Admin B's stale update was rejected "
        "with HTTP 409 Conflict."
    )

elif status_b == 200:
    print(
        "\nFAIL: Stale update unexpectedly succeeded. "
        "Investigate RowVersion handling."
    )

else:
    print(
        "\nUNEXPECTED RESPONSE: Check the API response above."
    )
