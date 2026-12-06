
-- ============================================================
-- AZURE FEE MANAGEMENT SYSTEM
-- File: 05_reminder_procedures.sql
-- Purpose: Automated overdue fee reminder procedures
-- ============================================================


-- ============================================================
-- 1. GET OVERDUE STUDENTS FOR REMINDERS
-- ============================================================

CREATE OR ALTER PROCEDURE dbo.usp_GetOverdueStudentsForReminder
AS
BEGIN
    SET NOCOUNT ON;

    -- Get the current business date in Indian Standard Time.
    DECLARE @TodayIST DATE =
        CAST(
            SYSUTCDATETIME()
            AT TIME ZONE 'UTC'
            AT TIME ZONE 'India Standard Time'
            AS DATE
        );

    -- Return students whose fees are overdue and unpaid.
    -- Exclude reminders already Sent or currently Pending.
    -- Failed reminders remain eligible for another attempt.

    SELECT
        s.StudentID,
        s.Name,
        s.Email,
        s.TotalFee,
        s.PaidAmount,
        s.Balance,
        s.DueDate,
        @TodayIST AS ReminderForDate
    FROM dbo.Students AS s
    WHERE
        s.DueDate < @TodayIST
        AND s.Balance > 0
        AND NOT EXISTS
        (
            SELECT 1
            FROM dbo.ReminderLog AS r
            WHERE r.StudentID = s.StudentID
              AND r.ReminderForDate = @TodayIST
              AND r.Status IN ('Sent', 'Pending')
        )
    ORDER BY
        s.DueDate ASC,
        s.StudentID ASC;
END;
GO


-- ============================================================
-- 2. CLAIM OR RETRY A STUDENT REMINDER
-- ============================================================

CREATE OR ALTER PROCEDURE dbo.usp_ClaimStudentReminder
    @StudentID INT,
    @ReminderForDate DATE,
    @Email NVARCHAR(255)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        -- Reclaim an existing failed reminder.
        -- Increment AttemptCount and reset the error message.

        UPDATE dbo.ReminderLog
        SET
            Status = 'Pending',
            AttemptCount = AttemptCount + 1,
            ReminderDate = SYSUTCDATETIME(),
            Email = @Email,
            ErrorMessage = NULL
        WHERE StudentID = @StudentID
          AND ReminderForDate = @ReminderForDate
          AND Status = 'Failed';

        IF @@ROWCOUNT = 1
        BEGIN
            COMMIT TRANSACTION;

            SELECT
                CAST(1 AS BIT) AS ReminderClaimed,
                'Pending' AS Status;

            RETURN;
        END;

        -- If no failed reminder exists, create a new record.
        -- Initial attempt count is 1.

        INSERT INTO dbo.ReminderLog
        (
            StudentID,
            ReminderForDate,
            ReminderDate,
            Email,
            Status,
            AttemptCount,
            ErrorMessage
        )
        VALUES
        (
            @StudentID,
            @ReminderForDate,
            SYSUTCDATETIME(),
            @Email,
            'Pending',
            1,
            NULL
        );

        COMMIT TRANSACTION;

        SELECT
            CAST(1 AS BIT) AS ReminderClaimed,
            'Pending' AS Status;

    END TRY
    BEGIN CATCH

        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;

        -- 2601 and 2627 indicate duplicate-key violations.
        IF ERROR_NUMBER() IN (2601, 2627)
        BEGIN
            SELECT
                CAST(0 AS BIT) AS ReminderClaimed,
                'AlreadyExists' AS Status;

            RETURN;
        END;

        THROW;
    END CATCH;
END;
GO


-- ============================================================
-- 3. UPDATE REMINDER DELIVERY STATUS
-- ============================================================

CREATE OR ALTER PROCEDURE dbo.usp_UpdateReminderStatus
    @StudentID INT,
    @ReminderForDate DATE,
    @Status NVARCHAR(20),
    @ErrorMessage NVARCHAR(1000) = NULL
AS
BEGIN
    SET NOCOUNT ON;

    -- Only Sent and Failed are valid final statuses.
    IF @Status NOT IN ('Sent', 'Failed')
    BEGIN
        THROW 50001, 'Invalid reminder status.', 1;
    END;

    -- Update the existing reminder record.
    UPDATE dbo.ReminderLog
    SET
        Status = @Status,
        AttemptCount = AttemptCount + 1,
        ErrorMessage = @ErrorMessage
    WHERE StudentID = @StudentID
      AND ReminderForDate = @ReminderForDate
      AND Status = 'Pending';

    SELECT @@ROWCOUNT AS RowsUpdated;
END;
GO
