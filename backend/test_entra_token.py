
import json
import jwt
import msal


# ============================================================
# 1. LOAD CONFIGURATION
# ============================================================

with open("local.settings.json", "r", encoding="utf-8") as file:
    settings = json.load(file)["Values"]

tenant_id = settings["ENTRA_TENANT_ID"]
client_id = settings["ENTRA_CLIENT_ID"]
api_client_id = settings["ENTRA_API_CLIENT_ID"]


# ============================================================
# 2. CONFIGURE MICROSOFT ENTRA AUTHENTICATION
# ============================================================

authority = f"https://login.microsoftonline.com/{tenant_id}"

scope = [
    f"api://{api_client_id}/access_as_user"
]

app = msal.PublicClientApplication(
    client_id=client_id,
    authority=authority
)


# ============================================================
# 3. START DEVICE-CODE AUTHENTICATION
# ============================================================

flow = app.initiate_device_flow(scopes=scope)

if "user_code" not in flow:
    raise RuntimeError(
        f"Device authentication failed: {flow}"
    )

print("\nMicrosoft Entra Device Authentication")
print("--------------------------------------")
print(flow["message"])

result = app.acquire_token_by_device_flow(flow)

if "access_token" not in result:
    raise RuntimeError(
        result.get(
            "error_description",
            "Access token acquisition failed."
        )
    )

token = result["access_token"]


# ============================================================
# 4. DECODE TOKEN CLAIMS FOR INSPECTION ONLY
# ============================================================

# IMPORTANT:
# This decoding does not verify the signature.
# It is only for inspecting claims.
# The actual API must perform cryptographic JWT validation.

claims = jwt.decode(
    token,
    options={
        "verify_signature": False,
        "verify_exp": False,
        "verify_aud": False,
        "verify_iss": False
    }
)


# ============================================================
# 5. DISPLAY IMPORTANT TOKEN CLAIMS
# ============================================================

print("\n======================================")
print("ACCESS TOKEN ACQUIRED SUCCESSFULLY")
print("======================================")

print("\nToken Identity")
print("--------------")

print("Audience (aud):", claims.get("aud"))
print("Issuer (iss):", claims.get("iss"))
print("Token Version (ver):", claims.get("ver"))
print("Tenant ID (tid):", claims.get("tid"))
print("Object ID (oid):", claims.get("oid"))

print("\nAuthorization")
print("--------------")

print("Scopes (scp):", claims.get("scp"))
print("Roles:", claims.get("roles"))

print("\nUser Identity")
print("-------------")

print("Preferred Username:", claims.get("preferred_username"))
print("UPN:", claims.get("upn"))
print("Unique Name:", claims.get("unique_name"))
print("Email:", claims.get("email"))

print("\n======================================")
print("TOKEN INSPECTION COMPLETED")
print("======================================")
