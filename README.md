# Azure Fee Management System

A serverless fee management system built using Microsoft Azure as part of the FusionPractices technical assignment.

I built this project to manage student fee payments, provide secure access to student and administrator APIs, and automatically send reminders for overdue payments.

The system uses Python Azure Functions for the backend, Azure SQL Database for storing fee records, and Azure Logic Apps for email automation.

## Project Overview

I divided the project into three main parts:

- **Student fee tracking:** Students can retrieve their fee details and check whether their payment is Paid, Partially Paid or Overdue.
- **Administrator operations:** Authorized administrators can view student fee records and update payment amounts. Updates are validated and recorded in an audit log.
- **Automated reminders:** An Azure Logic App retrieves overdue student records and sends email reminders automatically.

I also integrated API Management for API gateway controls, Microsoft Entra ID for authentication and authorization, and Application Insights for monitoring.

## Architecture

<p align="center">
  <img src="docs/architecture.svg" alt="Azure Fee Management System Architecture" width="100%">
</p>

### Azure Resources

I deployed the application resources in the `rg-fee-management-dev` resource group.

| Component | Azure resource | Configuration |
|---|---|---|
| Database | `fee-management-db` | Azure SQL Database, Serverless, General Purpose, 2 vCores |
| SQL Server | `sql-fee-management-dev` | Hosts the fee management database |
| Backend | `func-fee-management-dev` | Python 3.11 Azure Functions, Flex Consumption, 2 GB memory |
| API Gateway | `apim-fee-management-dev` | API Management, Consumption tier |
| Automation | `la-fee-reminders-dev` | Stateful Logic App, Consumption |
| Storage | `stfeemanagementdev` | Storage account used by the Functions runtime |
| Monitoring | `func-fee-management-dev` | Application Insights |
| Identity | `fee-management-api` | Microsoft Entra ID app registration and application roles |

**Primary region:** Central India.

**API Gateway URL:**

`https://apim-fee-management-dev.azure-api.net/fees`

## How the System Works

The application has two main workflows.

### 1. Student and Administrator API Workflow

1. A student or administrator sends a request through the API Management gateway.
2. API Management validates the subscription key and applies rate limiting.
3. The Python Azure Function validates the Microsoft Entra ID access token.
4. The backend checks the user's role and permissions.
5. For student requests, the backend also verifies that the authenticated user's object ID matches the requested student record.
6. The Function connects to Azure SQL using its system-assigned managed identity.
7. The database returns the fee details or saves an authorized payment update.
8. Application Insights collects request and execution telemetry.

### 2. Automated Reminder Workflow

1. The Logic App starts on its configured daily schedule.
2. It retrieves eligible overdue student records from Azure SQL.
3. Each record is checked against the reminder log to prevent duplicate reminders.
4. Eligible students receive an email through the Outlook.com connector.
5. The workflow records whether the reminder was sent or failed.

## Task 1: Azure SQL Database

I created the database to store student information, administrator details, payment records and reminder history.

The database contains four main tables:

| Table | Purpose |
|---|---|
| `Students` | Student details, total fees, paid amounts and due dates |
| `Administrators` | Registered administrators and their roles |
| `FeeAuditLog` | Previous and updated payment values, along with update details |
| `ReminderLog` | Reminder attempts and duplicate reminder prevention |

The `Students` table also contains an email address for notifications, an Entra object ID for student ownership validation, a row version for concurrency control and a computed balance.

### Database design and safeguards

I added database-level constraints and indexes to protect data integrity and support common queries.

- Check constraints prevent negative fees and payments greater than total fees.
- A unique constraint protects student email addresses.
- Indexes support student lookups, due-date queries and other frequently used columns.
- Row versioning helps detect concurrent administrator updates.
- Audit records preserve the history of payment changes.

I populated the database with **5,000 student records** to demonstrate that the solution can handle the assignment's required data volume.

![Azure SQL database containing 5,000 student records](docs/screenshots/01-database-5000-records.png)

The SQL scripts are available in the [`database/`](database/) directory.

## Task 2: Automated Overdue Fee Reminders

I implemented the reminder workflow using Azure Logic Apps instead of writing a separate scheduled application.

The Logic App `la-fee-reminders-dev` is configured to run daily at **9:00 AM IST**.

### How I implemented the workflow

1. I configured a recurrence trigger to start the workflow daily.
2. I used a SQL stored procedure to retrieve eligible overdue students.
3. A For Each loop processes the returned student records.
4. Before sending an email, another stored procedure checks whether a reminder has already been claimed for that student and date.
5. If the reminder is eligible, the Logic App sends an email using the Outlook.com connector.
6. A SQL stored procedure records the reminder result as sent or failed.

I used the Logic App's system-assigned managed identity for Azure SQL connectivity instead of storing database credentials in the workflow.

I also configured retry handling for SQL and email actions, along with a failure path to record unsuccessful reminder attempts.

### Workflow evidence

![Logic App reminder workflow](docs/screenshots/02-logic-app-workflow.png)

![Successful Logic App execution](docs/screenshots/03-logic-app-successful-run.png)

![Example overdue fee reminder email](docs/screenshots/04-reminder-email.png)

The stored procedures used by the workflow are maintained in `database/05_reminder_procedures.sql`.

## Task 3: Payment Status API

I implemented the backend using Python Azure Functions.

The student API retrieves fee details using a StudentID and calculates the payment status dynamically using the outstanding balance and due date.

| Payment status | Condition |
|---|---|
| Paid | Outstanding balance is zero |
| Partially Paid | Outstanding balance is greater than zero and the due date has not passed |
| Overdue | Outstanding balance is greater than zero and the due date has passed |

I calculate the status when the API is called instead of storing it as a database field. This avoids keeping a payment status that could become outdated when the due date passes.

### Student API

**Method:** `GET`

**Function endpoint:**

`/api/students/{student_id}/fee-status`

**API Management endpoint:**

`/fees/students/{student_id}/fee-status`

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

The student API requires a valid Entra ID Student role. I also added ownership validation by matching the authenticated user's object ID with the student record. This prevents one student from retrieving another student's fee details.

### Function App and API testing

![Python Azure Function App overview](docs/screenshots/05-function-app-overview.png)

![Payment status API response through API Management](docs/screenshots/06-payment-status-api.png)

## Task 4: API Management and Administrator Operations

I published the Azure Function APIs through Azure API Management so that the application has a single API gateway.

The API Management resource is `apim-fee-management-dev`.

### API Management configuration

I configured the following gateway controls:

- Subscription key authentication.
- Rate limiting of **10 calls per 60 seconds**.
- Rejection of requests without a valid subscription key.
- The supported `rate-limit` policy for the Consumption tier.

![API Management configuration](docs/screenshots/07-apim-overview.png)

### Microsoft Entra ID authentication and roles

I created a Microsoft Entra ID app registration named `fee-management-api`.

The application defines three roles:

- `Student`
- `FeeAdmin`
- `SuperAdmin`

The backend validates the access token, including its tenant, issuer, audience, signature and expiry, before checking the required role.

For administrator operations, I added another authorization check against the `Administrators` table. This ensures that the administrator is also registered in the application database.

![Microsoft Entra ID application roles](docs/screenshots/08-entra-app-roles.png)

### Administrator APIs

| Method | Function endpoint | Purpose |
|---|---|---|
| GET | `/api/manage/students/{student_id}/fee` | Retrieve a student's fee details |
| PUT | `/api/fees/students/{student_id}` | Update a student's paid amount |

The update endpoint validates the new payment amount and uses the student's row version to detect concurrent modifications.

When an update succeeds, the previous and updated payment values are recorded in `FeeAuditLog`.

The API Management update URL is:

`https://apim-fee-management-dev.azure-api.net/fees/fees/students/{student_id}`

I tested the APIs using Postman with the APIM subscription key and the appropriate Entra ID bearer token.

## Task 5: Monitoring and Scalability

### Application Insights

I enabled Application Insights for the Function App to monitor application requests and execution behaviour.

I used it to inspect:

- HTTP request counts and response codes.
- Function execution duration.
- Failed requests and exceptions.
- Application telemetry and diagnostic logs.
- Request patterns using KQL queries.

I used the following KQL query to group requests by Function name and HTTP response code:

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

This query helps identify frequently called endpoints, average response times and unsuccessful requests.

### Monitoring evidence

![Application Insights request monitoring](docs/screenshots/09-application-insights-requests.png)

![Application Insights KQL query and results](docs/screenshots/10-application-insights-kql.png)

### Scalability considerations

While designing the application, I considered the following points:

- **Database indexing:** Primary key and additional indexes support common student and due-date queries.
- **Serverless hosting:** Azure Functions Flex Consumption can scale based on incoming workload.
- **Managed identity:** Removes the need to store SQL passwords in application code.
- **Concurrency control:** SQL row versioning helps prevent conflicting administrator updates.
- **Reminder reliability:** Retry handling and reminder tracking help prevent duplicate notifications and record failures.
- **Database volume:** The database was populated with 5,000 records to demonstrate the required data volume.

The 5,000-record database test demonstrates record-volume handling. It should not be interpreted as a concurrent load test.

## API Reference

**Base API Management URL:**

`https://apim-fee-management-dev.azure-api.net/fees`

| Method | Endpoint | Access requirements |
|---|---|---|
| GET | `/health` | APIM subscription key |
| GET | `/students/{student_id}/fee-status` | Subscription key + Student Entra token |
| GET | `/manage/students/{student_id}/fee` | Subscription key + Administrator Entra token |
| PUT | `/fees/students/{student_id}` | Subscription key + Administrator Entra token |

The student endpoint only returns the authenticated student's own record. Administrator operations require an authorized administrator role.

## Problems I Addressed During Implementation

Building the application involved more than creating the Azure resources. I also had to handle database access, duplicate processing, authorization and concurrent updates.

| Problem | Why it matters | How I addressed it |
|---|---|---|
| Secure SQL connectivity | Database credentials should not be stored in application code | Configured managed identity for Function App and Logic App access to Azure SQL |
| Student accessing another student's record | Knowing a StudentID alone should not grant access | Validated the Entra ID user object ID against the student record |
| Duplicate reminder emails | A student could be processed again by a scheduled workflow | Added reminder claiming and duplicate prevention using the reminder log |
| Concurrent administrator updates | Two updates could overwrite each other | Used SQL row versioning to detect stale updates |
| Email delivery failures | External email services can fail temporarily | Configured retry handling and a failure path that records the reminder status |
| Invalid payment updates | Payment amounts must respect the total fee | Added request validation and database constraints |

These implementation decisions helped me understand how the services work together and how to handle common issues in a serverless application.

## Testing Results

I tested the main application workflows using Postman, SQL queries, Azure Portal and Logic App execution history.

| What I tested | Expected behaviour | Result |
|---|---|---|
| Student fee lookup | Fee details and payment status returned | Verified |
| Student without a valid subscription key | Request rejected | Verified |
| Student accessing another student's record | Access denied | Tested |
| Administrator retrieving a student record | Authorized fee details returned | Tested |
| Administrator updating a payment | Payment updated and audit record created | Tested |
| Payment amount greater than total fee | Validation error returned | Tested |
| Concurrent administrator updates | Stale update detected | Tested |
| Logic App reminder workflow | Eligible overdue records processed | Verified |
| Reminder email delivery | Email delivered through Outlook.com | Verified |
| Database record volume | 5,000 student records available | Verified |
| Application Insights | Request telemetry and KQL investigation | Verified |

The screenshots in `docs/screenshots/` provide evidence of the Azure configuration, API responses, reminder workflow and monitoring results.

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
├── apim/
│
├── logicapp/
│
├── frontend/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── load/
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

If I were extending this project beyond the assignment, I would consider:

- Using private endpoints and tighter network restrictions for Azure SQL and Storage.
- Adding infrastructure provisioning through Bicep or Terraform.
- Implementing a dedicated retry and recovery process for reminders that remain in a failed state.
- Using a verified organizational email domain for notifications.
- Building a frontend for students and administrators.
- Adding automated integration and load testing at higher concurrency levels.

## Deployment and Configuration

I developed and deployed the application using Azure Portal, Azure CLI, Python, Azure Functions Core Tools and GitHub.

Local configuration files and secrets are excluded from source control.

Deployment instructions, environment configuration and setup steps will be documented in [`docs/deployment-guide.md`](docs/deployment-guide.md).

---

**Note:** This project was developed as a technical assignment in a development environment. The Azure resource configurations and security controls described here represent the deployed development setup and should not be treated as a complete production security baseline.