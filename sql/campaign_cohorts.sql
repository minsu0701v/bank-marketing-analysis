-- Run from the project root with a MySQL 8 client and a selected schema.
-- Temporary tables keep each run independent of other sessions.
DROP TEMPORARY TABLE IF EXISTS campaign_cohort;
DROP TEMPORARY TABLE IF EXISTS campaign_rows;

CREATE TEMPORARY TABLE campaign_rows (
    source_row INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    age TINYINT UNSIGNED NOT NULL,
    job VARCHAR(20) NOT NULL,
    poutcome VARCHAR(16) NOT NULL,
    subscribed BOOLEAN NOT NULL
);

-- Keep source order as the timeline. The CSV has no full date column.
-- UCI fields have no embedded semicolons. Strip quotes after splitting so
-- the final field is read consistently with either LF or CRLF line endings.
LOAD DATA LOCAL INFILE 'bank-additional-full.csv'
INTO TABLE campaign_rows
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ';' ESCAPED BY ''
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(
    age, @job, @marital, @education, @default, @housing, @loan, @contact,
    @month, @day_of_week, @duration, @campaign, @pdays, @previous, @poutcome,
    @emp_var_rate, @cons_price_idx, @cons_conf_idx, @euribor3m, @nr_employed, @y
)
SET job = TRIM(BOTH '"' FROM @job),
    poutcome = TRIM(BOTH '"' FROM @poutcome),
    subscribed = TRIM(BOTH '"' FROM TRIM(TRAILING '\r' FROM @y)) = 'yes';

-- Previous campaign outcome is an attribute of each record in the full CSV.
SELECT
    poutcome,
    COUNT(*) AS records,
    SUM(subscribed) AS subscriptions,
    ROUND(100.0 * SUM(subscribed) / COUNT(*), 2) AS subscription_rate_pct
FROM campaign_rows
GROUP BY poutcome
ORDER BY poutcome;

-- Filter first, then use the earliest floor(80%) of this cohort for training.
CREATE TEMPORARY TABLE campaign_cohort (PRIMARY KEY (source_row)) AS
WITH numbered AS (
    SELECT
        source_row,
        age,
        job,
        subscribed,
        ROW_NUMBER() OVER (ORDER BY source_row) AS cohort_row,
        COUNT(*) OVER () AS cohort_size
    FROM campaign_rows
    WHERE poutcome = 'nonexistent'
)
SELECT
    source_row,
    job,
    age,
    CASE
        WHEN age < 30 THEN '<30'
        WHEN age < 40 THEN '30-39'
        WHEN age < 50 THEN '40-49'
        WHEN age < 60 THEN '50-59'
        ELSE '60+'
    END AS age_group,
    subscribed,
    CASE WHEN cohort_row <= (cohort_size * 4) DIV 5 THEN 'Train' ELSE 'Test' END AS split
FROM numbered;

SELECT
    split,
    COUNT(*) AS records,
    MIN(source_row) AS first_source_row,
    MAX(source_row) AS last_source_row,
    SUM(subscribed) AS subscriptions,
    ROUND(100.0 * SUM(subscribed) / COUNT(*), 2) AS subscription_rate_pct,
    CASE WHEN split = 'Test' THEN COUNT(*) DIV 10 END AS contact_budget
FROM campaign_cohort
GROUP BY split
ORDER BY first_source_row;
