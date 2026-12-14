-- Paste and run this entire script in MySQL Workbench (MySQL 8.4).
-- Fixed Test results from results/tableau_selection_policy_comparison.csv, ILP 포착 우선.
CREATE DATABASE IF NOT EXISTS bank_marketing CHARACTER SET utf8mb4;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW bank_marketing.tableau_campaign_ilp_capture_groups (
    job, age_group, test_records, test_subscriptions, selected_records, selected_subscriptions
) AS
SELECT *
FROM (
    VALUES
        ROW('admin.', '<30', 410, 117, 3, 2),
        ROW('admin.', '30-39', 909, 197, 76, 31),
        ROW('admin.', '40-49', 333, 85, 7, 2),
        ROW('admin.', '50-59', 195, 69, 9, 4),
        ROW('admin.', '60+', 33, 13, 1, 0),
        ROW('blue-collar', '<30', 266, 34, 0, 0),
        ROW('blue-collar', '30-39', 733, 77, 2, 1),
        ROW('blue-collar', '40-49', 403, 37, 0, 0),
        ROW('blue-collar', '50-59', 152, 32, 1, 0),
        ROW('blue-collar', '60+', 15, 2, 0, 0),
        ROW('entrepreneur', '<30', 17, 0, 0, 0),
        ROW('entrepreneur', '30-39', 80, 17, 7, 4),
        ROW('entrepreneur', '40-49', 64, 14, 7, 4),
        ROW('entrepreneur', '50-59', 44, 8, 0, 0),
        ROW('entrepreneur', '60+', 6, 4, 0, 0),
        ROW('housemaid', '<30', 8, 2, 0, 0),
        ROW('housemaid', '30-39', 34, 6, 0, 0),
        ROW('housemaid', '40-49', 19, 6, 0, 0),
        ROW('housemaid', '50-59', 35, 8, 0, 0),
        ROW('housemaid', '60+', 29, 12, 6, 2),
        ROW('management', '<30', 44, 8, 5, 2),
        ROW('management', '30-39', 176, 38, 35, 10),
        ROW('management', '40-49', 126, 23, 34, 9),
        ROW('management', '50-59', 98, 25, 11, 4),
        ROW('management', '60+', 15, 4, 2, 1),
        ROW('retired', '<30', 1, 0, 0, 0),
        ROW('retired', '30-39', 5, 1, 0, 0),
        ROW('retired', '40-49', 8, 2, 2, 1),
        ROW('retired', '50-59', 89, 26, 9, 1),
        ROW('retired', '60+', 355, 141, 202, 84),
        ROW('self-employed', '<30', 60, 14, 6, 2),
        ROW('self-employed', '30-39', 99, 25, 30, 10),
        ROW('self-employed', '40-49', 37, 11, 14, 5),
        ROW('self-employed', '50-59', 34, 3, 9, 1),
        ROW('self-employed', '60+', 8, 0, 0, 0),
        ROW('services', '<30', 134, 24, 0, 0),
        ROW('services', '30-39', 323, 46, 0, 0),
        ROW('services', '40-49', 133, 15, 0, 0),
        ROW('services', '50-59', 54, 8, 1, 0),
        ROW('services', '60+', 2, 0, 0, 0),
        ROW('student', '<30', 289, 93, 194, 64),
        ROW('student', '30-39', 53, 15, 19, 6),
        ROW('student', '40-49', 1, 0, 0, 0),
        ROW('technician', '<30', 176, 39, 2, 1),
        ROW('technician', '30-39', 489, 106, 8, 3),
        ROW('technician', '40-49', 161, 35, 1, 0),
        ROW('technician', '50-59', 96, 28, 0, 0),
        ROW('technician', '60+', 19, 5, 0, 0),
        ROW('unemployed', '<30', 38, 11, 0, 0),
        ROW('unemployed', '30-39', 72, 16, 0, 0),
        ROW('unemployed', '40-49', 55, 12, 0, 0),
        ROW('unemployed', '50-59', 28, 13, 0, 0),
        ROW('unemployed', '60+', 5, 1, 0, 0),
        ROW('unknown', '<30', 7, 3, 3, 3),
        ROW('unknown', '30-39', 13, 2, 0, 0),
        ROW('unknown', '40-49', 6, 1, 2, 1),
        ROW('unknown', '50-59', 10, 1, 1, 0),
        ROW('unknown', '60+', 9, 2, 2, 1)
) AS cohort_totals;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW bank_marketing.tableau_campaign_ilp_capture AS
WITH scopes AS (
    SELECT 1 AS scope_order, '선정 후보' AS candidate_scope
    UNION ALL
    SELECT 2, '전체 후보'
),
heatmap AS (
    SELECT
        'ilp_capture_priority' AS model_name,
        s.scope_order,
        s.candidate_scope,
        g.job,
        g.age_group,
        CASE g.age_group
            WHEN '<30' THEN 1
            WHEN '30-39' THEN 2
            WHEN '40-49' THEN 3
            WHEN '50-59' THEN 4
            WHEN '60+' THEN 5
        END AS age_order,
        CASE s.scope_order WHEN 1 THEN g.selected_records ELSE g.test_records END AS candidate_count,
        CASE s.scope_order WHEN 1 THEN g.selected_subscriptions ELSE g.test_subscriptions END AS subscription_count
    FROM bank_marketing.tableau_campaign_ilp_capture_groups AS g
    CROSS JOIN scopes AS s
)
SELECT
    heatmap.*,
    CONCAT(subscription_count, ' / ', candidate_count) AS mark_label,
    subscription_count / NULLIF(candidate_count, 0) AS subscription_rate
FROM heatmap;

SELECT
    candidate_scope,
    SUM(candidate_count) AS candidates,
    SUM(subscription_count) AS subscriptions,
    SUM(CASE WHEN age_group = '40-49' THEN candidate_count ELSE 0 END) AS age_40_to_49_candidates,
    SUM(CASE WHEN age_group = '40-49' THEN subscription_count ELSE 0 END) AS age_40_to_49_subscriptions
FROM bank_marketing.tableau_campaign_ilp_capture
GROUP BY scope_order, candidate_scope
ORDER BY scope_order;
