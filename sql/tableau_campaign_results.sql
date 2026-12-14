-- Rank the full Test pool before Tableau filters by job or age group.
CREATE OR REPLACE SQL SECURITY INVOKER VIEW bank_marketing.tableau_campaign_results AS
WITH test_budget AS (
    SELECT COUNT(*) DIV 10 AS contact_budget
    FROM bank_marketing.campaign_model_data
    WHERE split = 'Test'
),
ranked AS (
    SELECT
        p.model_name,
        c.source_row,
        c.job,
        c.age_group,
        c.subscribed,
        p.score,
        ROW_NUMBER() OVER (
            PARTITION BY p.model_name
            ORDER BY p.score DESC, p.source_row
        ) AS selection_rank
    FROM bank_marketing.model_predictions AS p
    JOIN bank_marketing.campaign_model_data AS c ON c.source_row = p.source_row
    WHERE c.split = 'Test'
)
SELECT
    r.model_name,
    r.source_row,
    r.job,
    r.age_group,
    r.subscribed,
    r.score,
    r.selection_rank,
    r.selection_rank <= t.contact_budget AS selected,
    (r.selection_rank <= t.contact_budget) AND (r.subscribed = 1) AS captured,
    (r.selection_rank > t.contact_budget) AND (r.subscribed = 1) AS missed
FROM ranked AS r
CROSS JOIN test_budget AS t;

SELECT
    model_name,
    COUNT(*) AS test_records,
    SUM(selected) AS selected,
    SUM(captured) AS captured,
    SUM(missed) AS missed,
    ROUND(100.0 * SUM(captured) / NULLIF(SUM(selected), 0), 2) AS selected_rate_pct,
    ROUND(100.0 * SUM(subscribed) / COUNT(*), 2) AS test_rate_pct,
    ROUND(SUM(captured) * COUNT(*) / NULLIF(SUM(selected) * SUM(subscribed), 0), 2) AS lift
FROM bank_marketing.tableau_campaign_results
GROUP BY model_name
ORDER BY model_name;
