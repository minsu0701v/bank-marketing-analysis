-- Optional refresh after running mysql_modeling.py --ilp-capture.
-- Create the dashboard view once with tableau_campaign_ilp_capture.sql.
CREATE OR REPLACE SQL SECURITY INVOKER VIEW bank_marketing.tableau_campaign_ilp_capture_groups AS
SELECT
    c.job,
    c.age_group,
    COUNT(*) AS test_records,
    SUM(c.subscribed) AS test_subscriptions,
    SUM(p.selected) AS selected_records,
    SUM(p.selected AND c.subscribed = 1) AS selected_subscriptions
FROM bank_marketing.campaign_model_data AS c
JOIN bank_marketing.ilp_capture_campaign_selections AS p ON p.source_row = c.source_row
WHERE c.split = 'Test'
GROUP BY c.job, c.age_group;
