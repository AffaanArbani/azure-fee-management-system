
# Azure Logic App - Automated Fee Reminder System

## 1. Overview

The Fee Reminder Logic App automates the process of identifying students with overdue fee payments and sending email reminders.

It integrates Azure SQL Database with Outlook to retrieve overdue student records, prevent duplicate reminders, send notifications, and maintain reminder delivery status.

**Azure Resource:** `la-fee-reminders-dev`  
**Resource Group:** `rg-fee-management-dev`  
**Hosting Plan:** Consumption  
**Workflow Type:** Stateful  
**Authentication:** System-assigned Managed Identity  
**Email Connector:** Outlook.com

## 2. Architecture

```text
       Recurrence Trigger
          (9:00 AM IST)
                |
                v
       Azure SQL Database
                |
                v
   usp_GetOverdueStudentsForReminder
                |
                v
             For Each
                |
                v
      usp_ClaimStudentReminder
                |
                v
          Claim Condition
           /          \
        True           False
         |               |
         v               v
    Send Email       Skip Student
         |
         v
     Email Result
       /      \
  Success     Failure
     |           |
     v           v
  Update       Update
  Status       Status
  Sent         Failed
```

## 3. Workflow Execution

### Step 1: Recurrence Trigger

The workflow starts automatically based on a daily recurrence schedule.

- Frequency: Daily
- Scheduled time: 9:00 AM
- Time zone: India Standard Time

### Step 2: Retrieve Overdue Students

The Logic App executes:

`dbo.usp_GetOverdueStudentsForReminder`

The procedure retrieves students satisfying:

- DueDate is earlier than the current Indian business date.
- Outstanding balance is greater than zero.
- No reminder for the current date has already been sent or is currently pending.

Failed reminders remain eligible for another attempt.

### Step 3: Iterate Through Students

The `For each` control processes the overdue student records returned by SQL.

Each student is processed independently through the reminder claim and email workflow.

### Step 4: Claim Reminder

The Logic App executes:

`dbo.usp_ClaimStudentReminder`

Parameters:

- StudentID
- ReminderForDate
- Email

The procedure either creates a new Pending reminder or reclaims an existing Failed reminder.

If the reminder is already Pending or Sent, the claim is rejected to prevent duplicate processing.

### Step 5: Claim Condition

The workflow checks the `ReminderClaimed` output.

- True: Continue to email delivery.
- False: Skip email delivery.

### Step 6: Send Email

The Outlook.com connector sends an email to the student's registered email address.

The notification includes:

- Student name and ID
- Total course fee
- Amount already paid
- Outstanding balance
- Fee due date

### Step 7: Update Reminder Status

The workflow uses:

`dbo.usp_UpdateReminderStatus`

On successful email action:

- Status becomes `Sent`.

On email action failure or timeout:

- Status becomes `Failed`.
- Error details are stored when available.

## 4. Database Stored Procedures

| Stored Procedure | Responsibility |
|---|---|
| `usp_GetOverdueStudentsForReminder` | Retrieves overdue students eligible for reminders |
| `usp_ClaimStudentReminder` | Creates or reclaims a reminder |
| `usp_UpdateReminderStatus` | Updates delivery status |

### ReminderLog Table

The `dbo.ReminderLog` table tracks notification processing.

Important columns:

- ReminderID
- StudentID
- ReminderForDate
- ReminderDate
- Email
- Status
- AttemptCount
- ErrorMessage

A unique constraint on StudentID and ReminderForDate prevents multiple reminder records for the same student and business date.

## 5. Duplicate Prevention and Retry Handling

The workflow uses SQL-based reminder claiming to avoid duplicate processing.

| Existing status | Behaviour |
|---|---|
| No record | Create Pending reminder |
| Pending | Reject duplicate claim |
| Sent | Reject duplicate claim |
| Failed | Reclaim and retry |

When a failed reminder is reclaimed:

- Status changes to Pending.
- AttemptCount increments.
- Previous ErrorMessage is cleared.
- ReminderDate is refreshed.

The SQL retry and duplicate-claim behaviour was tested directly against Azure SQL Database.

**Note:** SQL retry recovery was verified independently. End-to-end recovery through an actual failed Outlook delivery still requires testing.

## 6. Security

The Logic App uses a system-assigned Managed Identity to authenticate to Azure SQL Database.

The database grants the Logic App identity execution permissions on the three reminder stored procedures.

No SQL username or password is stored in the workflow for database authentication.

Email delivery uses the configured Outlook.com connector connection.

## 7. Monitoring and Error Handling

Workflow execution can be monitored through:

Azure Portal → Logic Apps → `la-fee-reminders-dev` → Runs history.

The workflow includes a failure-handling scope configured to run when the email action fails or times out.

The reminder status is updated in SQL to support recovery and troubleshooting.

## 8. Testing Performed

| Test | Result |
|---|---|
| Retrieve overdue student records | Verified |
| Initial reminder claim | Passed |
| Simulated email failure | Passed |
| Reclaim failed reminder | Passed |
| Attempt counter increment | Passed |
| Duplicate claim prevention | Passed |
| Outlook email delivery | Tested successfully |
| Email failure and automatic retry end-to-end | Pending |

## 9. Azure Service Configuration

| Component | Configuration |
|---|---|
| Logic App | `la-fee-reminders-dev` |
| Hosting | Consumption |
| Workflow | Stateful |
| Database | Azure SQL Database |
| SQL Authentication | Managed Identity |
| Email | Outlook.com connector |
| Schedule | Daily, 9:00 AM IST |
| Reminder Tracking | `dbo.ReminderLog` |

## 10. Operational Considerations

- Keep the workflow disabled during development when automatic email delivery is not required.
- Verify recipient addresses before enabling scheduled execution.
- Monitor failed workflow runs and reminder statuses.
- Avoid exposing connector credentials or exported connection secrets.
- Consider a bounded retry policy and dead-letter handling for a production implementation.
