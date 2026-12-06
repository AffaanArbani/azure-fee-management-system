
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
    -- Exclude students who already have a reminder record
    -- for the current business date.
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
        )
    ORDER BY
        s.DueDate ASC,
        s.StudentID ASC;
END;
GO


CREATE OR ALTER PROCEDURE dbo.usp_ClaimStudentReminder
    @StudentID INT,
    @ReminderForDate DATE,
    @Email NVARCHAR(255)
AS
BEGIN
    SET NOCOUNT ON;

    BEGIN TRY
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
            0,
            NULL
        );

        SELECT
            CAST(1 AS BIT) AS ReminderClaimed,
            'Pending' AS Status;
    END TRY
    BEGIN CATCH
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


CREATE OR ALTER PROCEDURE dbo.usp_UpdateReminderStatus
    @StudentID INT,
    @ReminderForDate DATE,
    @Status NVARCHAR(20),
    @ErrorMessage NVARCHAR(1000) = NULL
AS
BEGIN
    SET NOCOUNT ON;

    IF @Status NOT IN ('Sent', 'Failed')
    BEGIN
        THROW 50001, 'Invalid reminder status.', 1;
    END;

    UPDATE dbo.ReminderLog
    SET
        Status = @Status,
        AttemptCount = AttemptCount + 1,
        ErrorMessage = @ErrorMessage
    WHERE StudentID = @StudentID
      AND ReminderForDate = @ReminderForDate
      AND Status IN ('Pending', 'Failed');

    SELECT @@ROWCOUNT AS RowsUpdated;
END;
GO
