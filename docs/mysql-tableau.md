# MySQL·Tableau 재현

[프로젝트 README로 돌아가기](../README.md)

[README의 실행 안내](../README.md#실행)에 따라 프로젝트 루트에 원본 CSV를 준비한다.

## MySQL에서 캠페인 집계 재현

[캠페인 집계 SQL](../sql/campaign_cohorts.sql)은 이전 캠페인 결과별 가입률과 Train/Test 분할을 계산한다. 원본 행 순서를 유지한 채 이전 캠페인 이력이 없는 행을 먼저 고르고, 그중 앞쪽 80%를 Train에 배정한다.

`ROW_NUMBER() OVER (ORDER BY source_row)`로 이력 없는 행에 순번을 매긴다. 전체 건수에 `4`를 곱해 `DIV 5`한 값까지 Train, 이후는 Test다. `source_row`는 CSV의 헤더를 제외한 1부터 시작하는 행 번호다.

프로젝트 루트에 원본 CSV를 둔 상태에서 MySQL 8 클라이언트로 접속한다. `mysql`이 PATH에 없으면 `mysql.exe`의 전체 경로를 사용한다. 서버의 `local_infile`이 켜져 있어야 하며, 클라이언트 옵션으로 가져올 수 있는 파일의 위치를 프로젝트 폴더로 제한한다. [MySQL 파일 가져오기 문서](https://dev.mysql.com/doc/refman/8.4/en/load-data-local-security.html)

```powershell
mysql -u root -p --load-data-local-dir="$($PWD.Path)"
```

```sql
CREATE DATABASE IF NOT EXISTS bank_marketing;
USE bank_marketing;
SOURCE sql/campaign_cohorts.sql;
```

| 이전 캠페인 결과 | 기록 | 실제 가입 | 가입률 |
|---|---:|---:|---:|
| `failure` | 4,252 | 605 | 14.23% |
| `nonexistent` | 35,563 | 3,141 | 8.83% |
| `success` | 1,373 | 894 | 65.11% |

| 구간 | 기록 | 실제 가입 | 가입률 |
|---|---:|---:|---:|
| Train | 28,450 | 1,604 | 5.64% |
| Test | 7,113 | 1,537 | 21.61% |

MySQL 8.4에서 집계와 35,563건의 구간 배정이 Python 결과와 일치했다. Test 전화 예산은 711건이다. 두 구간의 전체 가입률에 차이가 있으므로, 선정 기준의 성과는 같은 Test 구간과 전화 예산으로 비교한다.

스크립트를 실행한 MySQL 연결에서 `campaign_cohort` 임시 테이블을 읽을 수 있다. 표본 수 보정 가입률과 로지스틱 회귀 학습에는 Train만 사용한다.

```sql
SELECT source_row, job, age, age_group, subscribed
FROM campaign_cohort
WHERE split = 'Train'
ORDER BY source_row;
```

## MySQL 모델 비교와 Tableau 연결

1. `campaign_cohorts.sql`을 실행한 MySQL 연결에서 `CREATE TABLE campaign_model_data AS SELECT * FROM campaign_cohort;`로 분리 결과를 저장한다. `campaign_model_data`는 처음 한 번 만든다.
2. PowerShell에서 `python -m pip install "PyMySQL[rsa]"`로 Python 연결 패키지를 설치하고 `python .\mysql_modeling.py`를 실행한다. 직업·연령대와 직업·나이 스플라인 모델이 각각 Test 7,113건의 점수를 `model_predictions`에 저장한다.
3. MySQL Workbench에서 [Tableau용 SQL](../sql/tableau_campaign_results.sql)을 전체 실행한다. `tableau_campaign_results` 뷰는 모델마다 점수 순서로 상위 711건을 선정한다. 동점 순서는 `source_row`가 결정한다. 집계 결과는 모델별 선정 711건, 포착 가입 255건, 놓친 가입 1,282건, Lift 1.66배다.
4. Tableau Desktop의 MySQL 커넥터에서 서버 `127.0.0.1`, 포트 `3306`, 데이터베이스 `bank_marketing`으로 연결하고 `tableau_campaign_results`를 선택한다. Tableau 연결에는 MySQL Unicode ODBC 드라이버가 필요하다. [Tableau MySQL 연결 안내](https://help.tableau.com/current/pro/desktop/en-us/examples_mysql.htm)

첫 워크시트에서 행에 `job`, 열에 `age_group`, 색상에 `SUM(missed)`를 놓는다. 툴팁에 `SUM(selected)`와 `SUM(captured)`를 넣고, `model_name`을 단일 선택 필터로 표시하면 두 모델의 분포를 각각 확인할 수 있다.

표본 수 보정 전후를 비교하려면 Workbench에서 [가입률 점수 SQL](../sql/campaign_rate_scores.sql)을 실행한다. Train에서 직업·연령대별 관측률(`job_age_observed`)과 같은 직업 가입률을 기준으로 강도 50을 적용한 보정률(`job_age_smoothed`)을 구해 `model_predictions`에 저장한다. Tableau에서 데이터 원본을 새로 고친 뒤 열에 `Model Name`, `Age Group` 순서로 놓고 이 두 기준을 필터에서 선택한다. `SUM(Selected)`를 레이블에 놓으면 집단별로 전화 대상이 얼마나 바뀌었는지 비교할 수 있다.

## Tableau에서 ILP 포착 우선 대시보드 재현

1. MySQL Workbench의 쿼리 탭에서 SQL 파일 전체를 실행한다. 파일에 후반 Test 집계가 들어 있다. 마지막 쿼리에서 선정군 711건 중 가입 259건이 나오는지 확인한다. [ILP 대시보드 SQL](../sql/tableau_campaign_ilp_capture.sql)
2. Tableau에서 MySQL에 연결하고 `bank_marketing.tableau_campaign_ilp_capture` 뷰를 선택한다.
3. 행에 `job`, 열에 `candidate_scope`와 `age_group`을 순서대로 놓는다. `candidate_scope`는 `scope_order`, `age_group`은 `age_order` 기준으로 오름차순 정렬한다. 마크 유형은 **사각형**, 레이블은 `ATTR(mark_label)`, 색상은 `AVG(subscription_rate)`로 설정한다.

선정 명단을 다시 계산해 뷰에 반영하려면 `campaign_model_data`를 준비하고 `python .\mysql_modeling.py --ilp-capture`를 실행한 뒤 선정 명단용 SQL을 실행한다. [선정 명단용 SQL](../sql/tableau_campaign_ilp_capture_live.sql)

## Tableau에서 선정 후보와 전체 후보 나란히 보기

1. `campaign_model_data`를 만든 뒤 프로젝트 루트에서 `python .\mysql_modeling.py --balanced`를 실행한다. 원본 CSV의 고객 변수로 학습한 점수와 동점 처리 순서를 `balanced_campaign_scores`에 저장한다.
2. Workbench에서 [Tableau용 SQL](../sql/tableau_campaign_results.sql), [히트맵 SQL](../sql/tableau_campaign_heatmap.sql)을 순서대로 실행한다. MySQL은 연령대별로 최대 248명을 남긴 뒤 전체 점수순으로 711명을 선정한다. 같은 점수에서는 보조 점수, 시드 42 순서로 정렬한다.
3. Tableau MySQL 연결에서 `tableau_campaign_heatmap`을 선택한다. `model_name` 단일 선택 필터에서 `job_age_balanced`를 고른다. `job`을 행에, `candidate_scope`, `age_group`을 순서대로 열에 놓는다. 열은 각각 `scope_order`, `age_order` 기준으로 오름차순 정렬한다.
4. 마크 유형은 **사각형**, 레이블은 `ATTR(mark_label)`, 색상은 `AVG(subscription_rate)`로 설정한다. `0 / 0`은 해당 집단에서 선정한 사람이 없는 셀이다. 기존 스플라인을 보려면 모델 필터에서 `job_age_spline`을 고른다.
