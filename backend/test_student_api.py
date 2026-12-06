
import os
import msal
import requests
import jwt


# ============================================================
# 1. ENTRA ID CONFIGURATION
# ============================================================

TENANT_ID = os.environ["ENTRA_TENANT_ID"]
CLIENT_ID = os.environ["ENTRA_CLIENT_ID"]
API_CLIENT_ID = os.environ["ENTRA_API_CLIENT_ID"]

AUTHORITY = f"https://login.microsoftonline.com/{TENANT_ID}"

SCOPES = [
    f"api://{API_CLIENT_ID}/access_as_user"
]


# ============================================================
# 2. CREATE MSAL PUBLIC CLIENT
# ============================================================

app = msal.PublicClientApplication(
    client_id=CLIENT_ID,
    authority=AUTHORITY
)



# ============================================================
# 3. ACQUIRE STUDENT ACCESS TOKEN
#    Interactive Browser Authentication
# ============================================================

result = app.acquire_token_interactive(
    scopes=SCOPES,
    prompt="select_account"
)

if "access_token" not in result:
    raise RuntimeError(
        result.get(
            "error_description",
            "Token acquisition failed."
        )
    )

token = result["access_token"]
print("\nACCESS TOKEN FOR POSTMAN:\n")
print(token)

print("\nAccess token acquired successfully.")



# ============================================================
# 4. INSPECT TOKEN CLAIMS
# ============================================================

# Diagnostic decoding only.
# The API performs actual signature, issuer, audience and
# expiration validation.

claims = jwt.decode(
    token,
    options={
        "verify_signature": False,
        "verify_exp": False,
        "verify_aud": False,
        "verify_iss": False
    }
)

print("\n========== TOKEN DIAGNOSTICS ==========")
print("Token roles:", claims.get("roles"))
print("Token Object ID:", claims.get("oid"))
print("Token scopes:", claims.get("scp"))
print("=======================================\n")


# ============================================================
# 5. TEST STUDENT FEE STATUS API
# ============================================================

headers = {
    "Authorization": f"Bearer {token}"
}

student_url = (
    "https://func-fee-management-dev-b5h5ehgecdarcabj."
    "centralindia-01.azurewebsites.net"
    "/api/students/1010/fee-status"
)

student_response = requests.get(
    student_url,
    headers=headers,
    timeout=30
)

print("========== STUDENT API TEST ==========")
print("HTTP Status:", student_response.status_code)
print("Response:", student_response.text)
print("======================================\n")


# ============================================================
# 6. TEST ADMIN UPDATE API WITH STUDENT TOKEN
# ============================================================

admin_url = (
    "https://func-fee-management-dev-b5h5ehgecdarcabj."
    "centralindia-01.azurewebsites.net"
    "/api/fees/students/1010"
)

# Deliberately invalid/placeholder values.
# The API should reject the Student role before any database update.

admin_payload = {
    "paid_amount": 25000,
    "row_version": "0000000000000000"
}

admin_response = requests.put(
    admin_url,
    headers=headers,
    json=admin_payload,
    timeout=30
)

print("========== STUDENT ADMIN ACCESS TEST ==========")
print("HTTP Status:", admin_response.status_code)
print("Response:", admin_response.text)
print("===============================================\n")
