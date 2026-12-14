from argparse import ArgumentParser
from getpass import getpass

import pandas as pd
import pymysql
from scipy.special import expit
from threadpoolctl import threadpool_limits

from bank_marketing.data import chronological_split, load_campaign
from bank_marketing.scoring import fit_age_spline, logistic_scores
from campaign_ilp import ContactCaps, select_ilp
from campaign_selection_experiment import prepare_window


BALANCED_MODEL = "job_age_education_credit_housing"
ILP_CAPTURE_POLICY = ContactCaps(job_cap=30, age_cap=30, age_floor="proportional_50", min_per_job=False)


def balanced_window(db_train, db_test):
    train, test = chronological_split(load_campaign())
    for csv_rows, db_rows in ((train, db_train), (test, db_test)):
        expected = csv_rows.assign(source_row=csv_rows.index + 1)[db_rows.columns]
        if not expected.reset_index(drop=True).astype(str).equals(db_rows.astype(str)):
            raise ValueError("원본 CSV와 MySQL의 Train/Test 데이터가 일치하지 않습니다.")

    with threadpool_limits(limits=1, user_api="blas"):
        return prepare_window(train, test)


def balanced_score_rows(window, source_rows):
    return [
        (int(source_row), float(score), float(tiebreak_score), int(tie_order))
        for source_row, score, tiebreak_score, tie_order in zip(
            source_rows,
            window["scores"][BALANCED_MODEL],
            window["secondary_scores"],
            window["tie_orders"]["seed_42"],
            strict=True,
        )
    ]


def ilp_capture_rows(window, source_rows):
    selections, status = select_ilp(window, BALANCED_MODEL, ILP_CAPTURE_POLICY, ("seed_42",))
    if status != "optimal":
        raise RuntimeError(f"ILP 포착 우선 선정을 완료하지 못했습니다. 솔버 상태 {status}")
    selected_positions = set(selections["seed_42"])
    probabilities = expit(window["scores"][BALANCED_MODEL])
    return [
        (int(source_row), float(probability), position in selected_positions)
        for position, (source_row, probability) in enumerate(zip(source_rows, probabilities, strict=True))
    ]


def save_balanced_scores(cursor, rows):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS balanced_campaign_scores (
            source_row INT UNSIGNED NOT NULL PRIMARY KEY,
            score DOUBLE NOT NULL,
            secondary_score DOUBLE NOT NULL,
            tie_order INT UNSIGNED NOT NULL
        ) ENGINE=InnoDB
    """)
    cursor.execute("DELETE FROM balanced_campaign_scores")
    cursor.executemany("""
        INSERT INTO balanced_campaign_scores (source_row, score, secondary_score, tie_order)
        VALUES (%s, %s, %s, %s)
    """, rows)


def save_mysql_scores(conn, include_balanced, include_ilp_capture=False):
    with conn.cursor() as cursor:
        cursor.execute("""
            SELECT source_row, job, age, age_group, subscribed
            FROM campaign_model_data
            WHERE split = 'Train'
            ORDER BY source_row
        """)
        train = pd.DataFrame(cursor.fetchall())

        cursor.execute("""
            SELECT source_row, job, age, age_group, subscribed
            FROM campaign_model_data
            WHERE split = 'Test'
            ORDER BY source_row
        """)
        test = pd.DataFrame(cursor.fetchall())

        age_group_scores = logistic_scores(train, test[["job", "age_group"]])
        spline_model = fit_age_spline(train)
        age_spline_scores = spline_model.decision_function(test[["job", "age"]])
        scores_by_model = {
            "job_age_group": age_group_scores,
            "job_age_spline": age_spline_scores,
        }
        if include_balanced or include_ilp_capture:
            window = balanced_window(train, test)
        if include_ilp_capture:
            capture_rows = ilp_capture_rows(window, test["source_row"])

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS model_predictions (
                model_name VARCHAR(40) NOT NULL,
                source_row INT UNSIGNED NOT NULL,
                score DOUBLE NOT NULL,
                PRIMARY KEY (model_name, source_row)
            ) ENGINE=InnoDB
        """)

        if include_ilp_capture:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS ilp_capture_campaign_selections (
                    source_row INT UNSIGNED NOT NULL PRIMARY KEY,
                    subscription_probability DOUBLE NOT NULL,
                    selected BOOLEAN NOT NULL
                ) ENGINE=InnoDB
            """)

        if include_balanced:
            balanced_rows = balanced_score_rows(window, test["source_row"])
            save_balanced_scores(cursor, balanced_rows)

        if include_ilp_capture:
            cursor.execute("DELETE FROM ilp_capture_campaign_selections")
            cursor.executemany("""
                INSERT INTO ilp_capture_campaign_selections (source_row, subscription_probability, selected)
                VALUES (%s, %s, %s)
            """, capture_rows)

        for model_name, scores in scores_by_model.items():
            rows = [
                (model_name, int(source_row), float(score))
                for source_row, score in zip(test["source_row"], scores, strict=True)
            ]
            cursor.executemany("""
                INSERT INTO model_predictions (model_name, source_row, score)
                VALUES (%s, %s, %s) AS prediction
                ON DUPLICATE KEY UPDATE score = prediction.score
            """, rows)

        conn.commit()

        cursor.execute("""
            SELECT model_name, COUNT(*) AS records
            FROM model_predictions
            WHERE model_name IN (%s, %s)
            GROUP BY model_name
            ORDER BY model_name
        """, tuple(scores_by_model))
        saved_counts = cursor.fetchall()

    if include_balanced:
        saved_counts.append({"model_name": "job_age_balanced", "records": len(balanced_rows)})
    if include_ilp_capture:
        saved_counts.append({"model_name": "ilp_capture_priority", "records": len(capture_rows)})
    return saved_counts


def main():
    parser = ArgumentParser()
    parser.add_argument("--balanced", action="store_true", help="균형 정책 점수도 MySQL에 저장")
    parser.add_argument("--ilp-capture", action="store_true", help="ILP 포착 우선 선정 결과도 MySQL에 저장")
    args = parser.parse_args()

    with pymysql.connect(
        host="127.0.0.1",
        user="root",
        password=getpass("MySQL 비밀번호: "),
        database="bank_marketing",
        cursorclass=pymysql.cursors.DictCursor,
    ) as conn:
        saved_counts = save_mysql_scores(conn, args.balanced, args.ilp_capture)

    for row in saved_counts:
        print(f"{row['model_name']}: {row['records']:,}건 저장")


if __name__ == "__main__":
    main()
