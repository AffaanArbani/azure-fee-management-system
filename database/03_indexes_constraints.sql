
-- ============================================================
-- AZURE FEE MANAGEMENT SYSTEM
-- File: 03_indexes_constraints.sql
-- Purpose: Improve query performance
-- ============================================================

-- 1. Index for finding students with upcoming or overdue fees
IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE name = 'IX_Students_DueDate'
      AND object_id = OBJECT_ID('dbo.Students')
)
BEGIN
    CREATE NONCLUSTERED INDEX IX_Students_DueDate
    ON dbo.Students (DueDate)
    INCLUDE (Name, Email, TotalFee, PaidAmount, Balance);
END;
GO

-- 2. Index for looking up students by course
IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE name = 'IX_Students_Course'
      AND object_id = OBJECT_ID('dbo.Students')
)
BEGIN
    CREATE NONCLUSTERED INDEX IX_Students_Course
    ON dbo.Students (Course);
END;
GO

-- 3. Index for retrieving a student's fee audit history
IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE name = 'IX_FeeAuditLog_StudentID_UpdatedAt'
      AND object_id = OBJECT_ID('dbo.FeeAuditLog')
)
BEGIN
    CREATE NONCLUSTERED INDEX IX_FeeAuditLog_StudentID_UpdatedAt
    ON dbo.FeeAuditLog (StudentID, UpdatedAt DESC);
END;
GO

-- 4. Index for checking reminder history
IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE name = 'IX_ReminderLog_StudentID_ReminderDate'
      AND object_id = OBJECT_ID('dbo.ReminderLog')
)
BEGIN
    CREATE NONCLUSTERED INDEX IX_ReminderLog_StudentID_ReminderDate
    ON dbo.ReminderLog (StudentID, ReminderDate DESC)
    INCLUDE (Status);
END;
GO

-- 5. Index for filtering reminders by delivery status
IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE name = 'IX_ReminderLog_Status'
      AND object_id = OBJECT_ID('dbo.ReminderLog')
)
BEGIN
    CREATE NONCLUSTERED INDEX IX_ReminderLog_Status
    ON dbo.ReminderLog (Status);
END;
GO
