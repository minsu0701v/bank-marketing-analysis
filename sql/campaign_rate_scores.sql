-- Use Train counts to score both policies for every candidate in Test.
INSERT INTO bank_marketing.model_predictions (model_name, source_row, score)
WITH train_groups AS (
    SELECT job, age_group, COUNT(*) AS records, SUM(subscribed) AS subscriptions
    FROM bank_marketing.campaign_model_data
    WHERE split = 'Train'
    GROUP BY job, age_group
),
train_jobs AS (
    SELECT
        job,
        CAST(SUM(subscriptions) AS DOUBLE) / SUM(records) AS prior_rate
    FROM train_groups
    GROUP BY job
),
train_overall AS (
    SELECT CAST(SUM(subscriptions) AS DOUBLE) / NULLIF(SUM(records), 0) AS prior_rate
    FROM train_groups
),
test_groups AS (
    SELECT
        c.source_row,
        g.records,
        g.subscriptions,
        COALESCE(j.prior_rate, o.prior_rate) AS prior_rate
    FROM bank_marketing.campaign_model_data AS c
    LEFT JOIN train_groups AS g ON g.job = c.job AND g.age_group = c.age_group
    LEFT JOIN train_jobs AS j ON j.job = c.job
    CROSS JOIN train_overall AS o
    WHERE c.split = 'Test'
),
policies AS (
    SELECT 'job_age_observed' AS model_name, 0 AS prior_weight
    UNION ALL
    SELECT 'job_age_smoothed', 50
),
probabilities AS (
    SELECT
        p.model_name,
        t.source_row,
        CASE
            WHEN t.records IS NULL THEN t.prior_rate
            ELSE (t.subscriptions + p.prior_weight * t.prior_rate) / (t.records + p.prior_weight)
        END AS probability
    FROM test_groups AS t
    CROSS JOIN policies AS p
)
SELECT scored.model_name, scored.source_row, scored.score
FROM (
    -- Match the log-odds scale used by the logistic models in Tableau.
    -- Bound probabilities at 0 and 1 so every score is finite.
    SELECT
        model_name,
        source_row,
        LN(GREATEST(probability, 0.000000000001) /
           GREATEST(1 - probability, 0.000000000001)) AS score
    FROM probabilities
) AS scored
ON DUPLICATE KEY UPDATE score = scored.score;
