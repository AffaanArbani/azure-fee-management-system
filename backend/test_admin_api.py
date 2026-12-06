
import json
import urllib.request
import urllib.error

import jwt
from msal import PublicClientApplication


# ============================================================
# 1. LOAD LOCAL AZURE FUNCTION SETTINGS
# ============================================================

with open("local.settings.json", "r") as file:
    settings = json.load(file)["Values"]

tenant_id = settings["ENTRA_TENANT_ID"]
client_id = settings["ENTRA_CLIENT_ID"]
api_client_id = settings["ENTRA_API_CLIENT_ID"]

authority = (
    f"https://login.microsoftonline.com/{tenant_id}"
)


# ============================================================
# 2. AUTHENTICATE USING MICROSOFT ENTRA ID
# ============================================================

app = PublicClientApplication(
    client_id=client_id,
    authority=authority
)

flow = app.initiate_device_flow(
    scopes=[
        f"api://{api_client_id}/access_as_user"
    ]
)

if "user_code" not in flow:
    raise RuntimeError(
        f"Device flow failed: {flow}"
    )

print("\nAdministrator sign-in required:")
print(flow["message"])

result = app.acquire_token_by_device_flow(flow)

if "access_token" not in result:
    raise RuntimeError(
        result.get(
            "error_description",
            "Token acquisition failed."
        )
    )

token = result["access_token"]

print("\nAccess token acquired successfully.")


# ============================================================
# 3. INSPECT TOKEN CLAIMS
# ============================================================

# Diagnostic decoding only.
# The Azure Function independently validates the JWT signature.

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


# Stop if the signed-in user is not an administrator.
if not {"FeeAdmin", "SuperAdmin"}.intersection(roles):
    raise PermissionError(
        "Signed-in account does not have FeeAdmin or SuperAdmin role."
    )


# ============================================================
# 4. PREPARE ADMINISTRATOR FEE UPDATE
# ============================================================

# Student 1002: Priya Patel
# TotalFee: 80000
# Current PaidAmount: 45000
#
# Submit the same amount to test administrator authorization.
# This does not increase the student's payment.

student_id = 1002

payload = {
    "paid_amount": 45000,
    "row_version": "0000000000000fa2"
}


# ============================================================
# 5. SEND PUT REQUEST TO AZURE FUNCTION
# ============================================================

url = (
    f"http://localhost:7071/api/fees/students/{student_id}"
)

request = urllib.request.Request(
    url,
    data=json.dumps(payload).encode("utf-8"),
    headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    },
    method="PUT"
)


# ============================================================
# 6. DISPLAY API RESPONSE
# ============================================================

try:
    with urllib.request.urlopen(
        request,
        timeout=30
    ) as response:

        print("\n========== ADMIN API RESPONSE ==========")
        print("HTTP Status:", response.status)
        print("Response:", response.read().decode("utf-8"))
        print("========================================")

except urllib.error.HTTPError as error:

    print("\n========== ADMIN API RESPONSE ==========")
    print("HTTP Status:", error.code)
    print("Response:", error.read().decode("utf-8"))
    print("========================================")

except urllib.error.URLError as error:

    print("\nConnection error:", error.reason)
