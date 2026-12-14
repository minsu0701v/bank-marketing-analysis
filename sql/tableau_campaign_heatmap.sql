-- Run tableau_campaign_results.sql and mysql_modeling.py --balanced first.
CREATE OR REPLACE SQL SECURITY INVOKER VIEW bank_marketing.tableau_balanced_campaign_results AS
WITH test_budget AS (
    SELECT COUNT(*) DIV 10 AS contact_budget
    FROM bank_marketing.campaign_model_data
    WHERE split = 'Test'
),
age_ranked AS (
    SELECT
        c.source_row,
        c.job,
        c.age_group,
        c.subscribed,
        p.score,
        p.secondary_score,
        p.tie_order,
        ROW_NUMBER() OVER (
            PARTITION BY c.age_group
            ORDER BY p.score DESC, p.secondary_score DESC, p.tie_order, c.source_row
        ) AS age_rank
    FROM bank_marketing.campaign_model_data AS c
    JOIN bank_marketing.balanced_campaign_scores AS p ON p.source_row = c.source_row
    WHERE c.split = 'Test'
),
ranked AS (
    SELECT
        a.*,
        b.contact_budget,
        a.age_rank <= (b.contact_budget * 35) DIV 100 AS within_age_cap,
        ROW_NUMBER() OVER (
            ORDER BY
                (a.age_rank <= (b.contact_budget * 35) DIV 100) DESC,
                a.score DESC, a.secondary_score DESC, a.tie_order, a.source_row
        ) AS selection_rank
    FROM age_ranked AS a
    CROSS JOIN test_budget AS b
),
decisions AS (
    SELECT *, within_age_cap AND selection_rank <= contact_budget AS selected
    FROM ranked
)
SELECT
    'job_age_balanced' AS model_name,
    source_row,
    job,
    age_group,
    subscribed,
    score,
    selection_rank,
    selected,
    selected AND subscribed = 1 AS captured,
    (NOT selected) AND subscribed = 1 AS missed
FROM decisions;

-- One row per model, candidate scope, job, and age group.
CREATE OR REPLACE SQL SECURITY INVOKER VIEW bank_marketing.tableau_campaign_heatmap AS
WITH model_results AS (
    SELECT model_name, job, age_group, subscribed, selected, captured
    FROM bank_marketing.tableau_campaign_results
    UNION ALL
    SELECT model_name, job, age_group, subscribed, selected, captured
    FROM bank_marketing.tableau_balanced_campaign_results
),
group_totals AS (
    SELECT
        model_name,
        job,
        age_group,
        COUNT(*) AS test_records,
        SUM(subscribed) AS test_subscriptions,
        SUM(selected) AS selected_records,
        SUM(captured) AS selected_subscriptions
    FROM model_results
    GROUP BY model_name, job, age_group
),
scopes AS (
    SELECT 1 AS scope_order, '선정 후보' AS candidate_scope
    UNION ALL
    SELECT 2, '전체 후보'
),
heatmap AS (
    SELECT
        g.model_name,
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
    FROM group_totals AS g
    CROSS JOIN scopes AS s
)
SELECT
    heatmap.*,
    CONCAT(subscription_count, ' / ', candidate_count) AS mark_label,
    subscription_count / NULLIF(candidate_count, 0) AS subscription_rate
FROM heatmap;

SELECT
    candidate_scope,
    SUM(subscription_count) AS subscriptions,
    SUM(candidate_count) AS candidates
FROM bank_marketing.tableau_campaign_heatmap
WHERE model_name = 'job_age_balanced'
GROUP BY scope_order, candidate_scope
ORDER BY scope_order;
