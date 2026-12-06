
-- ============================================================
-- AZURE FEE MANAGEMENT SYSTEM
-- File: 01_create_tables.sql
-- Purpose: Create core database tables
-- ============================================================

-- 1. STUDENTS TABLE
IF OBJECT_ID('dbo.Students', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.Students
    (
        StudentID INT IDENTITY(1001,1) NOT NULL,
        Name NVARCHAR(100) NOT NULL,
        Email NVARCHAR(255) NOT NULL,
        Course NVARCHAR(100) NOT NULL,

        TotalFee DECIMAL(12,2) NOT NULL,
        PaidAmount DECIMAL(12,2) NOT NULL
            CONSTRAINT DF_Students_PaidAmount DEFAULT 0,

        DueDate DATE NOT NULL,

        CreatedAt DATETIME2(0) NOT NULL
            CONSTRAINT DF_Students_CreatedAt DEFAULT SYSUTCDATETIME(),

        -- Automatically changes when the row is updated.
        -- Used for optimistic concurrency control.
        RowVersion ROWVERSION NOT NULL,

        -- Automatically calculated outstanding balance.
        Balance AS (TotalFee - PaidAmount) PERSISTED,

        CONSTRAINT PK_Students PRIMARY KEY (StudentID),

        CONSTRAINT UQ_Students_Email UNIQUE (Email),

        CONSTRAINT CK_Students_TotalFee
            CHECK (TotalFee >= 0),

        CONSTRAINT CK_Students_PaidAmount
            CHECK (PaidAmount >= 0 AND PaidAmount <= TotalFee)
    );
END;
GO


-- 2. ADMINISTRATORS TABLE
IF OBJECT_ID('dbo.Administrators', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.Administrators
    (
        AdminID INT IDENTITY(1,1) NOT NULL,
        Name NVARCHAR(100) NOT NULL,
        Email NVARCHAR(255) NOT NULL,
        Role NVARCHAR(50) NOT NULL,

        CreatedAt DATETIME2(0) NOT NULL
            CONSTRAINT DF_Administrators_CreatedAt DEFAULT SYSUTCDATETIME(),

        CONSTRAINT PK_Administrators PRIMARY KEY (AdminID),

        CONSTRAINT UQ_Administrators_Email UNIQUE (Email),

        CONSTRAINT CK_Administrators_Role
            CHECK (Role IN ('FeeAdmin', 'SuperAdmin'))
    );
END;
GO


-- 3. FEE AUDIT LOG
-- Stores the history of administrator fee updates.
IF OBJECT_ID('dbo.FeeAuditLog', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.FeeAuditLog
    (
        AuditID BIGINT IDENTITY(1,1) NOT NULL,
        StudentID INT NOT NULL,

        OldPaidAmount DECIMAL(12,2) NOT NULL,
        NewPaidAmount DECIMAL(12,2) NOT NULL,

        UpdatedBy NVARCHAR(255) NOT NULL,

        UpdatedAt DATETIME2(0) NOT NULL
            CONSTRAINT DF_FeeAuditLog_UpdatedAt DEFAULT SYSUTCDATETIME(),

        CONSTRAINT PK_FeeAuditLog PRIMARY KEY (AuditID),

        CONSTRAINT FK_FeeAuditLog_Students
            FOREIGN KEY (StudentID)
            REFERENCES dbo.Students(StudentID),

        CONSTRAINT CK_FeeAuditLog_Amounts
            CHECK (OldPaidAmount >= 0 AND NewPaidAmount >= 0)
    );
END;
GO


-- 4. REMINDER LOG
-- Tracks reminder delivery, failures and retry attempts.
IF OBJECT_ID('dbo.ReminderLog', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.ReminderLog
    (
        ReminderID BIGINT IDENTITY(1,1) NOT NULL,
        StudentID INT NOT NULL,

        -- UTC date for which the reminder is being sent.
        ReminderForDate DATE NOT NULL,

        ReminderDate DATETIME2(0) NOT NULL
            CONSTRAINT DF_ReminderLog_ReminderDate DEFAULT SYSUTCDATETIME(),

        Email NVARCHAR(255) NOT NULL,

        Status NVARCHAR(20) NOT NULL
            CONSTRAINT DF_ReminderLog_Status DEFAULT 'Pending',

        AttemptCount INT NOT NULL
            CONSTRAINT DF_ReminderLog_AttemptCount DEFAULT 0,

        ErrorMessage NVARCHAR(1000) NULL,

        CONSTRAINT PK_ReminderLog PRIMARY KEY (ReminderID),

        CONSTRAINT FK_ReminderLog_Students
            FOREIGN KEY (StudentID)
            REFERENCES dbo.Students(StudentID),

        CONSTRAINT CK_ReminderLog_Status
            CHECK (Status IN ('Pending', 'Sent', 'Failed')),

        CONSTRAINT CK_ReminderLog_AttemptCount
            CHECK (AttemptCount >= 0),

        -- Prevents multiple reminder records for the same
        -- student and reminder date.
        CONSTRAINT UQ_ReminderLog_Student_ReminderDate
            UNIQUE (StudentID, ReminderForDate)
    );
END;
GO
