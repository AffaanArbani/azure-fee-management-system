
-- ============================================================
-- AZURE FEE MANAGEMENT SYSTEM
-- File: 04_fee_queries.sql
-- Purpose: Payment status and fee retrieval queries
-- ============================================================

-- 1. Retrieve fee details for a specific student
-- Replace 1001 with the required StudentID.

DECLARE @StudentID INT = 1001;

SELECT
    StudentID,
    Name,
    Email,
    Course,
    TotalFee,
    PaidAmount,
    Balance,
    DueDate,
    CASE
        WHEN Balance <= 0 THEN 'Paid'
        WHEN DueDate < CAST(GETDATE() AS DATE) THEN 'Overdue'
        ELSE 'Partially Paid'
    END AS PaymentStatus
FROM dbo.Students
WHERE StudentID = @StudentID;
GO

-- 2. Retrieve all overdue students
SELECT
    StudentID,
    Name,
    Email,
    Course,
    TotalFee,
    PaidAmount,
    Balance,
    DueDate
FROM dbo.Students
WHERE Balance > 0
  AND DueDate < CAST(GETDATE() AS DATE)
ORDER BY DueDate ASC;
GO

-- 3. Retrieve all partially paid students
SELECT
    StudentID,
    Name,
    Email,
    Course,
    TotalFee,
    PaidAmount,
    Balance,
    DueDate
FROM dbo.Students
WHERE Balance > 0
  AND DueDate >= CAST(GETDATE() AS DATE)
ORDER BY DueDate ASC;
GO

-- 4. Retrieve all fully paid students
SELECT
    StudentID,
    Name,
    Email,
    Course,
    TotalFee,
    PaidAmount,
    Balance,
    DueDate
FROM dbo.Students
WHERE Balance <= 0
ORDER BY Name;
GO

-- 5. Payment summary for administrators
SELECT
    COUNT(*) AS TotalStudents,
    SUM(TotalFee) AS TotalFees,
    SUM(PaidAmount) AS TotalCollected,
    SUM(Balance) AS TotalOutstanding,
    SUM(CASE WHEN Balance <= 0 THEN 1 ELSE 0 END) AS PaidStudents,
    SUM(CASE
        WHEN Balance > 0
         AND DueDate >= CAST(GETDATE() AS DATE)
        THEN 1 ELSE 0
    END) AS PartiallyPaidStudents,
    SUM(CASE
        WHEN Balance > 0
         AND DueDate < CAST(GETDATE() AS DATE)
        THEN 1 ELSE 0
    END) AS OverdueStudents
FROM dbo.Students;
GO
