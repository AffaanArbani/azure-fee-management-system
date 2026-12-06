# Deployment Guide: Azure Fee Management System

This guide explains how I deployed the Fee Management System using Azure Portal, VS Code, Python and Azure Functions Core Tools.

The application uses Azure SQL Database, Python Azure Functions, Logic Apps, API Management and Microsoft Entra ID.

Everything is deployed under the `rg-fee-management-dev` resource group, with the primary resources in **Central India**.

![Azure Fee Management System Architecture](architecture.svg)

## Resources Created

| Resource | Name | Purpose |
|---|---|---|
| Resource Group | `rg-fee-management-dev` | Holds application resources |
| Azure SQL Server | `sql-fee-management-dev` | Database hosting |
| Azure SQL Database | `fee-management-db` | Student and payment records |
| Storage Account | `stfeemanagementdev` | Function runtime storage |
| Function App | `func-fee-management-dev` | Python APIs |
| API Management | `apim-fee-management-dev` | API gateway, keys and rate limiting |
| Logic App | `la-fee-reminders-dev` | Scheduled email reminders |
| Application Insights | `func-fee-management-dev` | Application monitoring |
| Entra App Registration | `fee-management-api` | Authentication and application roles |

**API Base URL:**

`https://apim-fee-management-dev.azure-api.net/fees`

## Prerequisites

- Azure subscription with resource creation permissions.
- Azure CLI and Azure Functions Core Tools v4.
- Python 3.11.
- VS Code with Azure Functions extension.
- Git and Postman.
- SQL Server Management Studio or Azure Portal Query Editor.

Install the Python dependencies:

```cmd
cd backend
pip install -r requirements.txt
```

## 1. Azure SQL Database

1. Create the resource group `rg-fee-management-dev` in Central India.
2. Create SQL Server `sql-fee-management-dev`.
3. Create database `fee-management-db` using General Purpose Serverless, 2 vCores.
4. Configure SQL firewall access for development.
5. Open Query Editor and execute the scripts in this order:

| Script | Purpose |
|---|---|
| `database/01_create_tables.sql` | Creates database tables |
| `database/02_insert_sample_data.sql` | Inserts sample records |
| `database/03_indexes_constraints.sql` | Adds constraints and indexes |
| `database/04_fee_queries.sql` | Fee status queries |
| `database/05_reminder_procedures.sql` | Reminder stored procedures |

Verify the database:

```sql
SELECT COUNT(*) AS TotalStudents
FROM dbo.Students;
```

Expected result: **5,000 students**.

## 2. Azure Functions

1. Create the Storage Account `stfeemanagementdev`.
2. Create Function App `func-fee-management-dev`.
3. Select Python 3.11 and Flex Consumption with 2 GB memory.
4. Enable Application Insights.
5. Enable the Function App's system-assigned managed identity.
6. Grant the identity the required permissions on Azure SQL.
7. Configure the application settings required by the backend.
8. Deploy the code from the `backend/` directory using VS Code or Azure Functions Core Tools.

### API Endpoints

| Method | Function route | Purpose |
|---|---|---|
| GET | `/api/health` | Health check |
| GET | `/api/students/{student_id}/fee-status` | Student fee status |
| GET | `/api/manage/students/{student_id}/fee` | Administrator fee lookup |
| PUT | `/api/fees/students/{student_id}` | Update student payment |

Verify the Function App and test the endpoints before proceeding.

## 3. Logic App: Fee Reminders

1. Create the stateful Consumption Logic App `la-fee-reminders-dev`.
2. Configure a daily recurrence at **9:00 AM IST**.
3. Connect to Azure SQL using the Logic App's managed identity.
4. Execute `usp_GetOverdueStudentsForReminder`.
5. Process the returned records using a For Each loop.
6. Execute `usp_ClaimStudentReminder` to prevent duplicate reminders.
7. Send eligible reminders using the Outlook.com connector.
8. Execute `usp_UpdateReminderStatus` to record successful or failed attempts.
9. Configure retry handling for SQL and email actions.

Run the workflow manually and verify its execution history and email delivery.

## 4. API Management

1. Create `apim-fee-management-dev` using the Consumption tier.
2. Import the Function App APIs.
3. Configure the API suffix as `fees`.
4. Enable subscription key authentication.
5. Configure the rate limit to **10 calls per 60 seconds**.
6. Test the APIs through the APIM gateway.

Requests must include the `Ocp-Apim-Subscription-Key` header.

Expected responses:

- Valid key: request proceeds.
- Missing or invalid key: HTTP 401.
- Rate limit exceeded: HTTP 429.

## 5. Microsoft Entra ID

1. Create the app registration `fee-management-api`.
2. Configure the API audience and token settings.
3. Create the application roles:
   - `Student`
   - `FeeAdmin`
   - `SuperAdmin`
4. Assign the appropriate roles to test users.
5. Verify backend token validation and authorization.

The backend checks the token's signature, issuer, audience, expiry and role claims.

For student requests, it also verifies ownership using the Entra object ID stored in the student record.

For administrator requests, it checks the required role and administrator registration in SQL.

## 6. Application Insights

Application Insights is enabled for the Function App.

Use it to inspect request counts, response codes, execution duration and failures.

Example KQL query:

```kusto
requests
| where timestamp > ago(24h)
| summarize
    Calls = count(),
    AvgDurationMs = round(avg(duration), 1),
    Failures = countif(success == false)
    by name, resultCode
| order by Calls desc
```

## 7. Testing

I used Postman, SQL queries, Azure Portal and Logic App run history to verify the application.

| Test | Expected result |
|---|---|
| Student fee lookup | Fee details and payment status |
| Invalid StudentID | Not-found response |
| Student accessing another record | Access denied |
| Administrator fee lookup | Authorized response |
| Administrator payment update | Updated record and audit entry |
| Invalid payment amount | HTTP 400 |
| Missing APIM key | HTTP 401 |
| APIM rate limit | HTTP 429 |
| Logic App execution | Eligible reminders processed |
| Email delivery | Reminder received |
| Database record count | 5,000 students |

## 8. Troubleshooting

| Problem | Resolution |
|---|---|
| Function cannot connect to SQL | Check managed identity and SQL permissions |
| Function returns 404 | Verify route configuration and deployment |
| Student authorization fails | Check token claims and student object ID |
| Administrator authorization fails | Verify Entra role and administrator registration |
| APIM returns 401 | Check subscription key |
| APIM returns 429 | Wait for the rate-limit window |
| Reminder is not sent | Inspect reminder eligibility and `ReminderLog` |
| Email action fails | Check Outlook connector and Logic App run history |

## 9. Clean-up

To avoid ongoing Azure charges:

1. Open Azure Portal.
2. Navigate to Resource Groups.
3. Select `rg-fee-management-dev`.
4. Review the resources.
5. Delete the resource group when the environment is no longer required.

Remove the Entra app registration separately if it is no longer needed.

---

**Note:** Resource names and configurations describe the development environment used for this assignment. Check subscription pricing and regional availability before recreating the resources.