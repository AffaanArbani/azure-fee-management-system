
-- ============================================================
-- AZURE FEE MANAGEMENT SYSTEM
-- File: 02_insert_sample_data.sql
-- Purpose: Insert 25 sample students and 2 administrators
-- Safe to execute multiple times
-- ============================================================

-- Insert students only when their email does not already exist.
INSERT INTO dbo.Students
    (Name, Email, Course, TotalFee, PaidAmount, DueDate)
SELECT
    S.Name, S.Email, S.Course, S.TotalFee, S.PaidAmount, S.DueDate
FROM
(
    VALUES
    ('Aarav Sharma', 'aarav.sharma@example.com', 'Data Science', 75000, 75000, '2026-12-01'),
    ('Priya Patel', 'priya.patel@example.com', 'Cloud Computing', 80000, 40000, '2026-12-20'),
    ('Rahul Verma', 'rahul.verma@example.com', 'Python Development', 60000, 20000, '2026-11-20'),
    ('Sneha Reddy', 'sneha.reddy@example.com', 'Data Analytics', 70000, 70000, '2026-12-15'),
    ('Arjun Mehta', 'arjun.mehta@example.com', 'Azure Administration', 85000, 0, '2026-11-15'),
    ('Isha Gupta', 'isha.gupta@example.com', 'Machine Learning', 90000, 45000, '2026-12-25'),
    ('Karan Singh', 'karan.singh@example.com', 'Big Data Engineering', 95000, 95000, '2026-12-10'),
    ('Ananya Rao', 'ananya.rao@example.com', 'Cloud Computing', 80000, 30000, '2026-11-25'),
    ('Vikram Joshi', 'vikram.joshi@example.com', 'Python Development', 60000, 60000, '2026-12-30'),
    ('Neha Kulkarni', 'neha.kulkarni@example.com', 'Data Science', 75000, 25000, '2026-11-10'),
    ('Rohan Das', 'rohan.das@example.com', 'Cyber Security', 88000, 88000, '2026-12-18'),
    ('Meera Nair', 'meera.nair@example.com', 'Data Analytics', 70000, 35000, '2026-11-28'),
    ('Aditya Kapoor', 'aditya.kapoor@example.com', 'Machine Learning', 90000, 0, '2026-12-28'),
    ('Pooja Shah', 'pooja.shah@example.com', 'Azure Administration', 85000, 50000, '2026-11-18'),
    ('Dev Malhotra', 'dev.malhotra@example.com', 'Big Data Engineering', 95000, 95000, '2026-12-22'),
    ('Kavya Iyer', 'kavya.iyer@example.com', 'Python Development', 60000, 15000, '2026-11-22'),
    ('Sahil Jain', 'sahil.jain@example.com', 'Cyber Security', 88000, 44000, '2026-12-12'),
    ('Riya Bose', 'riya.bose@example.com', 'Data Science', 75000, 75000, '2026-12-27'),
    ('Manish Yadav', 'manish.yadav@example.com', 'Cloud Computing', 80000, 20000, '2026-11-12'),
    ('Tanya Sinha', 'tanya.sinha@example.com', 'Data Analytics', 70000, 70000, '2026-12-08'),
    ('Nikhil Bhat', 'nikhil.bhat@example.com', 'Machine Learning', 90000, 30000, '2026-11-30'),
    ('Simran Kaur', 'simran.kaur@example.com', 'Azure Administration', 85000, 85000, '2026-12-29'),
    ('Amit Mishra', 'amit.mishra@example.com', 'Big Data Engineering', 95000, 0, '2026-11-05'),
    ('Diya Menon', 'diya.menon@example.com', 'Python Development', 60000, 40000, '2026-12-16'),
    ('Varun Chawla', 'varun.chawla@example.com', 'Cyber Security', 88000, 88000, '2026-12-31')
) AS S(Name, Email, Course, TotalFee, PaidAmount, DueDate)
WHERE NOT EXISTS
(
    SELECT 1
    FROM dbo.Students AS Existing
    WHERE Existing.Email = S.Email
);

-- Insert administrators only when their email does not exist.
INSERT INTO dbo.Administrators (Name, Email, Role)
SELECT S.Name, S.Email, S.Role
FROM
(
    VALUES
        ('System Administrator', 'admin@example.com', 'SuperAdmin'),
        ('Fee Manager', 'feeadmin@example.com', 'FeeAdmin')
) AS S(Name, Email, Role)
WHERE NOT EXISTS
(
    SELECT 1
    FROM dbo.Administrators AS Existing
    WHERE Existing.Email = S.Email
);
GO
