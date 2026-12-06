# Azure Fee Management System

A serverless fee management system built using Microsoft Azure. It allows students to check their fee payment status, administrators to securely view and update fee records, and the system to automatically send reminders for overdue payments.

This project was developed as part of the FusionPractices technical assignment.

## Project Overview

The system provides three main capabilities:

- **Student fee tracking:** Students can retrieve their fee details and see whether their payment is Paid, Partially Paid or Overdue.
- **Secure administrator operations:** Authorized administrators can view student fee details and update payments. Updates are validated and recorded in an audit log.
- **Automated reminders:** An Azure Logic App periodically retrieves overdue student records and sends email reminders.

The backend is implemented in Python using Azure Functions. Azure SQL Database stores the records, while API Management provides the API gateway.

## Architecture

![Azure Fee Management System Architecture](docs/architecture.svg)

### Azure Resources

All primary application resources are deployed in the `rg-fee-management-dev` resource group.

| Component | Azure resource | Configuration / responsibility |
|---|---|---|
| Database | `fee-management-db` | Azure SQL Database, Serverless, General Purpose, 2 vCores |
| SQL Server | `sql-fee-management-dev` | Hosts the fee management database |
| Backend | `func-fee-management-dev` | Python 3.11 Azure Functions, Flex Consumption, 2 GB memory |
| API Gateway | `apim-fee-management-dev` | API Management, Consumption tier |
| Automation | `la-fee-reminders-dev` | Stateful Logic App, Consumption |
| Storage | `stfeemanagementdev` | Storage account used by the Functions runtime |
| Monitoring | `func-fee-management-dev` | Application Insights telemetry |
| Identity | `fee-management-api` | Microsoft Entra ID app registration and application roles |

**Primary region:** Central India.

**API Gateway URL:**

`https://apim-fee-management-dev.azure-api.net/fees`

## How the System Works

1. A student or administrator sends an API request through API Management.
2. API Management validates the subscription key and applies the configured rate limit.
3. The Python Azure Function validates the Microsoft Entra ID token and checks the relevant role and permissions.
4. The Function connects to Azure SQL using its system-assigned managed identity.
5. The database returns the requested fee details or stores an authorized payment update.
6. Application Insights collects request telemetry for monitoring and investigation.
7. Independently, the Logic App retrieves overdue records from SQL, claims eligible reminders, sends emails through Outlook.com and records the result.

## Task 1: Azure SQL Database

The database contains four main tables:

| Table | Purpose |
|---|---|
| `Students` | Student details, total fees, paid amounts and due dates |
| `Administrators` | Registered administrators and their roles |
| `FeeAuditLog` | Records payment changes, previous values, new values and update details |
| `ReminderLog` | Tracks reminder attempts and prevents duplicate reminders |

The `Students` table also includes an email address for automated notifications, an Entra object ID for student ownership validation, a row version for concurrency control and a computed balance.

### Database safeguards

- Check constraints prevent negative fees and payments greater than total fees.
- A unique constraint protects student email addresses.
- Indexes support student lookups, due-date queries and other common operations.
- Row versioning helps detect conflicting administrator updates.
- Audit records preserve payment update history.

The database was populated with **5,000 student records** to demonstrate the required data volume.

![Azure SQL database containing 5,000 student records](docs/screenshots/01-database-5000-records.png)

SQL scripts are available in the [`database/`](database/) directory.

## Task 2: Automated Overdue Fee Reminders

The reminder workflow is implemented using the Azure Logic App `la-fee-reminders-dev`.

It is configured with a daily recurrence at **9:00 AM IST**.

### Workflow

1. The recurrence trigger starts the workflow.
2. A SQL stored procedure retrieves eligible overdue students.
3. A For Each loop processes the returned student records.
4. A reminder-claim stored procedure checks whether a reminder has already been claimed for that student and date.
5. If the reminder is eligible, the Logic App sends an email using the Outlook.com connector.
6. A SQL stored procedure records whether the email was sent or failed.

The Logic App connects to Azure SQL using its system-assigned managed identity rather than a SQL username and password.

SQL and email actions have retry handling configured. A separate failure path records unsuccessful email attempts.

### Workflow evidence

![Logic App reminder workflow](docs/screenshots/02-logic-app-workflow.png)

![Successful Logic App execution](docs/screenshots/03-logic-app-successful-run.png)

![Example overdue fee reminder email](docs/screenshots/04-reminder-email.png)

The workflow uses the stored procedures in `database/05_reminder_procedures.sql`.

## Task 3: Payment Status API

The backend is implemented using Python Azure Functions.

The student API retrieves fee information using a StudentID and calculates the payment status from the fee amounts and due date.

| Status | Condition |
|---|---|
| Paid | The outstanding balance is zero |
| Partially Paid | The balance is greater than zero and the due date has not passed |
| Overdue | The balance is greater than zero and the due date has passed |

The calculation is performed when the API is called, rather than storing a status that could become outdated.

### API endpoint

`GET /students/{student_id}/fee-status`

Example response:

```json
{
  "student_id": 1010,
  "name": "Neha Kulkarni",
  "course": "Data Science",
  "total_fee": 75000.0,
  "paid_amount": 25000.0,
  "balance": 50000.0,
  "due_date": "2026-11-10",
  "payment_status": "Overdue"
}
```

The student endpoint requires a valid Entra ID Student role and verifies that the authenticated user's object ID matches the student record.

![Python Azure Function App overview](docs/screenshots/05-function-app-overview.png)

![Payment status API test through API Management](docs/screenshots/06-payment-status-api.png)

## Task 4: API Management and Secure Administrator Operations

The Azure API Management resource `apim-fee-management-dev` exposes the Function App APIs through a single gateway.

### API Management configuration

- Subscription key authentication is enabled.
- A rate limit of **10 calls per 60 seconds** is configured.
- Requests without a valid subscription key are rejected.
- The Consumption tier uses the supported `rate-limit` policy.

![API Management overview](docs/screenshots/07-apim-overview.png)

### Administrator authentication and authorization

Microsoft Entra ID provides authentication and application roles.

The API app registration defines these roles:

- `Student`
- `FeeAdmin`
- `SuperAdmin`

The administrator endpoints require an authenticated Entra ID token containing an authorized administrator role. The backend also verifies that the administrator is registered in the `Administrators` table.

The backend validates the token, including its tenant, issuer, audience, signature and expiry, before checking the required permissions.

![Microsoft Entra ID application roles](docs/screenshots/08-entra-app-roles.png)

### Administrator endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/manage/students/{student_id}/fee` | Retrieve a student's fee details |
| PUT | `/fees/students/{student_id}` | Update a student's paid amount |

The update endpoint validates the new amount and uses the student's row version to detect concurrent modifications. Successful changes are recorded in `FeeAuditLog`.

The API gateway URL includes the `/fees` API suffix. Therefore, the administrator update URL is:

`https://apim-fee-management-dev.azure-api.net/fees/fees/students/{student_id}`

Requests are tested using Postman with both the APIM subscription key and the appropriate Entra ID bearer token.

## Task 5: Monitoring and Scalability

### Application Insights

Application Insights is enabled for the Function App.

It provides visibility into:

- HTTP requests and response codes
- Function execution duration
- Failed requests and exceptions
- Application telemetry and diagnostic logs
- KQL-based investigation

The following KQL query groups requests by Function name and HTTP response code:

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

This helps identify frequently called endpoints, response times and unsuccessful requests.

![Application Insights request monitoring](docs/screenshots/09-application-insights-requests.png)

![Application Insights KQL investigation](docs/screenshots/10-application-insights-kql.png)

### Scalability considerations

- The database contains 5,000 student records.
- Student fee lookups use the primary key.
- Due-date and other frequently queried columns have indexes.
- Azure Functions uses the Flex Consumption hosting plan and can scale based on workload.
- Managed identity avoids storing SQL credentials in application code.
- Row versioning protects against conflicting administrator updates.
- Logic App retry handling helps recover from transient failures.

## API Reference

**Base gateway URL:**

`https://apim-fee-management-dev.azure-api.net/fees`

| Method | Endpoint | Access |
|---|---|---|
| GET | `/health` | APIM subscription key |
| GET | `/students/{student_id}/fee-status` | Subscription key + Student Entra token |
| GET | `/manage/students/{student_id}/fee` | Subscription key + Administrator Entra token |
| PUT | `/fees/students/{student_id}` | Subscription key + Administrator Entra token |

The student API only returns the authenticated student's own record. Administrator operations require an authorized administrator role.

## Security Design

The project uses multiple security controls:

1. **API Management subscription keys:** Controls access to the API gateway.
2. **Rate limiting:** Limits requests to 10 calls per 60 seconds.
3. **Microsoft Entra ID:** Issues signed access tokens and defines application roles.
4. **Backend authorization:** Validates tokens and checks student ownership or administrator permissions.
5. **Managed identities:** Function App and Logic App authenticate to Azure SQL without storing SQL passwords.
6. **Database constraints:** Protect data integrity.
7. **Audit logging:** Records administrator payment updates.

## Deployment and Configuration

The project was developed and deployed using Azure Portal, Azure CLI, Python and Azure Functions Core Tools.

Local configuration files and secrets are excluded from source control.

For deployment instructions, see [`docs/deployment-guide.md`](docs/deployment-guide.md).

## Testing

The project was tested across the main functional and security paths:

- Student fee lookup and payment status calculation.
- Administrator fee retrieval.
- Administrator payment updates.
- Invalid fee amounts and missing student records.
- Stale row-version conflict handling.
- Student attempts to access administrator endpoints.
- API requests without subscription keys.
- API Management rate limiting.
- Logic App execution and email delivery.
- Database population with 5,000 student records.
- Application Insights request telemetry and KQL investigation.

Testing evidence is included in the `docs/screenshots/` directory.

## Project Structure

```text
azure-fee-management-system/
│
├── backend/
│   ├── function_app.py
│   ├── host.json
│   ├── requirements.txt
│   ├── admin/
│   ├── shared/
│   └── student/
│
├── database/
│   ├── 01_create_tables.sql
│   ├── 02_insert_sample_data.sql
│   ├── 03_indexes_constraints.sql
│   ├── 04_fee_queries.sql
│   └── 05_reminder_procedures.sql
│
├── automation/
│   └── logic-app-design.md
│
├── frontend/
│   ├── app.py
│   └── requirements.txt
│
├── tests/
│   └── unit/
│
├── deployment/
│
├── docs/
│   ├── architecture.svg
│   ├── deployment-guide.md
│   ├── demo-script.md
│   └── screenshots/
│
├── .env.example
├── .gitignore
└── README.md
```

## Technologies Used

- Python 3.11
- Azure Functions v4
- Azure SQL Database
- Azure API Management
- Azure Logic Apps
- Microsoft Entra ID
- Managed Identities
- Application Insights
- Outlook.com connector
- Postman
- Git and GitHub

## Future Improvements

For a production deployment, the following improvements would be considered:

- Use private endpoints and tighter network restrictions for SQL and Storage.
- Use private connectivity or restricted outbound access instead of broad Azure services firewall exceptions.
- Add a dedicated retry and recovery process for reminders that remain in a failed state.
- Add automated infrastructure provisioning using Bicep or Terraform.
- Use a verified organizational email domain for notifications.
- Add a frontend for students and administrators.
- Add automated integration and load testing at higher concurrency levels.

---

**Note:** This is a development assignment implementation. Azure resource names, hosting tiers and security settings describe the deployed development environment, not a production-ready configuration.