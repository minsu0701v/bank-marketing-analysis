# 은행 정기예금 마케팅 타깃 분석

포르투갈 은행의 정기예금 캠페인 기록으로, 전화 예산이 제한됐을 때 실제 가입을 얼마나 포착하면서 특정 직업과 연령대에 대한 선정 쏠림을 줄일 수 있는지 비교했다.

## 정책 비교

후반 Test 후보 7,113명 중 각 정책으로 같은 예산인 711명을 선정했다.

| 선정 정책 | 실제 가입 포착 | 상위 두 직업 비중 | 40~49세 선정 |
|---|---:|---:|---:|
| 기존 스플라인 | 255건 | 95.4% | 0명 |
| ILP 포착 우선 | 259건 | 59.9% | 67명 |
| ILP 포착·분산 균형 | 264건 | 69.8% | 2명 |
| ILP 분산 강화 | 257건 | 49.8% | 67명 |

`ILP 포착 우선`은 기존 스플라인보다 실제 가입을 4건 더 포착했고, 상위 두 직업 비중은 35.4%p 낮았다. `ILP 분산 강화`는 포착 우선보다 가입을 2건 적게 포착했고, 상위 두 직업 비중은 10.1%p 낮았다. 같은 Test를 반복해 사용한 탐색 결과다. [정책별 결과](results/campaign_selection_policy_summary.csv)

## 대시보드

직업·연령대별 히트맵에서 `ILP 포착 우선` 선정군과 후반 Test 전체 후보군의 가입률을 비교할 수 있다. HTML 파일을 내려받아 브라우저에서 열면 정책을 바꿔가며 볼 수 있다. [캠페인 대시보드 HTML](results/campaign-dashboard.html)

| 후반 Test 구분 | 후보 수 | 실제 가입 | 가입률 |
|---|---:|---:|---:|
| ILP 포착 우선 선정군 | 711 | 259 | 36.4% |
| 전체 후보군 | 7,113 | 1,537 | 21.6% |

전체 후보군에는 선정군이 포함된다. ILP 포착 우선은 40~49세에서 선정한 67명 중 실제 가입 22건을 포착했다.

## 데이터와 평가

전체 41,188건은 이전 캠페인 결과별 가입률을 살펴보는 데 사용했다. 고객 선정 실험에서는 이전 캠페인 이력이 없는 35,563건을 원본 시간순으로 나눴다. 앞선 28,450건은 Train, 뒤의 7,113건은 Test다. 각 방식의 선정 기준은 Train에서 정했다. Test에서는 후보 수의 10%를 내림한 711건을 전화 예산으로 사용했다. 실제 가입 기록은 선정 성과를 집계할 때 확인한다. [UCI Bank Marketing 데이터](https://archive.ics.uci.edu/dataset/222/bank+marketing)

## 주요 결과

선정 순위에서 점수가 같을 때는 난수 시드 42로 순서를 정했다.

| 선정 기준 | Test 711건 중 실제 가입 |
|---|---:|
| 직업별 과거 가입률 | 244 |
| 직업 × 연령대 가입률 곱 | 256 |
| 직업과 연령대를 사용한 L2 로지스틱 회귀 | 254 |
| 직업과 나이 스플라인을 사용한 L2 로지스틱 회귀 | 255 |

스플라인을 적용한 회귀는 기존 연령대 회귀와 가입 건수가 비슷했다. 이 방식은 30~59세에서 51건을 선정해 가입 14건을 포착했다.

직업·연령대별 관측 가입률을 해당 직업의 Train 가입률 쪽으로 보정하는 방법도 비교했다. Train 내부 검증에서 선정 성과를 기준으로 보정 강도 50을 골랐다. 후반 Test에서 보정 전후 실제 가입은 257건에서 253건으로 바뀌었고, 30~59세 가입 포착은 0건에서 15건으로 늘었다. 여러 비교에 같은 Test를 사용했으므로 위 결과는 탐색적으로 해석한다.

## 노트북

| 내용 | 파일 |
|---|---|
| 연령대 회귀와 나이 스플라인 비교 | [메인 노트북](logistic_regression.ipynb) |
| 직업 기준선과 가입률 곱 | [기준선과 선정 예산](notebooks/01_baselines.ipynb) |
| 교차집단 가입률과 표본 수 보정 | [표본 수 보정](notebooks/02_group_rates.ipynb) |
| 선정에 포함된 집단과 놓친 가입 | [선정 명단](notebooks/03_selected_customers.ipynb) |
| 예측 순위, 실제 가입률, 상호작용 | [순위 진단](notebooks/04_ranking_diagnostics.ipynb) |
| 시기별 경제 지표와 가입률 비교 | [경제 지표](notebooks/05_economic_context.ipynb) |
| 10회차 탐색과 활용 비교 | [운영 시뮬레이션](notebooks/06_campaign_simulation.ipynb) |
| 시그모이드와 로그 오즈 예제 | [회귀 개념](notebooks/07_logistic_concepts.ipynb) |

공통 데이터 처리와 평가 함수는 [bank_marketing](bank_marketing/)에 있다.

## 실행

1. UCI에서 Bank Marketing을 받은 뒤 압축 안의 `bank-additional.zip`에서 `bank-additional-full.csv`를 꺼내 프로젝트 루트에 둔다. [데이터 다운로드 페이지](https://archive.ics.uci.edu/dataset/222/bank+marketing)
2. Python 3.12 환경에서 아래 명령으로 의존성을 설치한다.

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. VS Code나 Jupyter에서 해당 Python 커널을 선택하고 [메인 노트북](logistic_regression.ipynb)의 셀을 위에서부터 실행한다. 데이터가 다른 위치에 있으면 `BANK_MARKETING_CSV` 환경 변수에 CSV 경로를 지정한다.

## MySQL에서 캠페인 집계 재현

[캠페인 집계 SQL](sql/campaign_cohorts.sql)은 이전 캠페인 결과별 가입률과 Train/Test 분할을 계산한다. 원본 행 순서를 유지한 채 이전 캠페인 이력이 없는 행을 먼저 고르고, 그중 앞쪽 80%를 Train에 배정한다.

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
3. MySQL Workbench에서 [Tableau용 SQL](sql/tableau_campaign_results.sql)을 전체 실행한다. `tableau_campaign_results` 뷰는 모델마다 점수 순서로 상위 711건을 선정한다. 동점 순서는 `source_row`가 결정한다. 집계 결과는 모델별 선정 711건, 포착 가입 255건, 놓친 가입 1,282건, Lift 1.66배다.
4. Tableau Desktop의 MySQL 커넥터에서 서버 `127.0.0.1`, 포트 `3306`, 데이터베이스 `bank_marketing`으로 연결하고 `tableau_campaign_results`를 선택한다. Tableau 연결에는 MySQL Unicode ODBC 드라이버가 필요하다. [Tableau MySQL 연결 안내](https://help.tableau.com/current/pro/desktop/en-us/examples_mysql.htm)

첫 워크시트에서 행에 `job`, 열에 `age_group`, 색상에 `SUM(missed)`를 놓는다. 툴팁에 `SUM(selected)`와 `SUM(captured)`를 넣고, `model_name`을 단일 선택 필터로 표시하면 두 모델의 분포를 각각 확인할 수 있다.

표본 수 보정 전후를 비교하려면 Workbench에서 [가입률 점수 SQL](sql/campaign_rate_scores.sql)을 실행한다. Train에서 직업·연령대별 관측률(`job_age_observed`)과 같은 직업 가입률을 기준으로 강도 50을 적용한 보정률(`job_age_smoothed`)을 구해 `model_predictions`에 저장한다. Tableau에서 데이터 원본을 새로 고친 뒤 열에 `Model Name`, `Age Group` 순서로 놓고 이 두 기준을 필터에서 선택한다. `SUM(Selected)`를 레이블에 놓으면 집단별로 전화 대상이 얼마나 바뀌었는지 비교할 수 있다.

## 고객 변수 조합 실험

```powershell
python .\campaign_feature_experiment.py
```

직업, 나이, 혼인 상태, 교육 수준, 채무불이행 여부, 주택대출, 개인대출로 만들 수 있는 127개 조합을 L2 로지스틱 회귀로 비교한다. Train 내부의 시간순 검증 3회에서 구간마다 상위 569건을 고르고, 원본 행 순서와 시드 42로 동점을 해소했을 때를 각각 집계한다. 교차집단 분산 모델은 두 동점 기준 모두에서 기존 스플라인만큼 가입을 포착한 조합 중 상위 두 직업·연령대 집단의 비중이 가장 낮은 조합이다. 연령대 분산 모델은 기준 모델 가입 포착의 90% 이상을 유지하면서 가장 많이 선정된 연령대의 비중을 가장 낮춘 조합이다. 모델은 검증 결과에서 고르고, Test에서는 원본 행 순서로 동점을 해소해 상위 711건을 비교한다.

[전체 검증 결과](results/campaign_feature_trials.csv)에서 조합별 성과를 확인할 수 있다. [Tableau 비교 CSV](results/tableau_feature_comparison.csv)는 텍스트 파일로 열어 `Job`을 행, `Model Name`과 `Age Group`을 열에, `SUM(Selected)`를 색상과 레이블에 놓는다. 선정 고객 실제 가입률은 `SUM([Captured]) / SUM([Selected])`, 평균 예측 확률은 `SUM([Expected Subscriptions]) / SUM([Selected])`로 계산한다.

## 동점 처리, 선정 상한과 누적 감쇠

```powershell
python .\campaign_selection_experiment.py
```

1차 점수가 같은 후보는 일곱 고객 변수로 학습한 회귀 점수로 다시 정렬하고, 그 점수도 같으면 시드 42로 순서를 정한다. 연령대 상한과 직업·연령대 상한을 넘긴 후보는 다음 후보로 넘어가며 같은 전화 예산을 채운다.

쏠림 완화 방식은 Train 내부 검증에서 원본 행 순서 또는 시드 42로 마지막 동점을 풀었을 때 각각 기존 스플라인 포착의 95% 이상을 기록하고, 가장 큰 연령대의 비중이 기존보다 높아지지 않은 정책 중 상위 두 직업·연령대 조합의 평균 비중이 가장 낮은 방식을 고른다. [Tableau 정책 비교 CSV](results/tableau_selection_policy_comparison.csv)에서 기존 스플라인, 스플라인에 직업·연령대별 40%와 연령대별 45% 상한을 적용한 방식, 검증으로 고른 쏠림 완화 방식을 비교할 수 있다.

같은 CSV에는 `포착·쏠림 균형`도 포함한다. 두 동점 처리 방식 모두에서 Train 내부 검증 구간마다 기존 스플라인 포착의 95% 이상을 유지하고, 가장 큰 연령대의 평균 비중이 줄어든 정책 중 상위 두 직업·연령대 조합의 평균 비중이 가장 낮은 방식을 골랐다. 선택한 모델은 직업, 나이 스플라인, 교육 수준, 채무불이행 여부, 주택대출을 사용하고 모든 연령대에 같은 35% 상한을 적용한다. 같은 Test에서 711건을 선정해 가입 247건을 포착했고, 상위 두 직업·연령대 조합의 합산 비중은 88.0%에서 68.2%로 줄었다.

### 직업·연령대별 누적 감쇠

`포착·쏠림 균형`의 모델과 보조 점수를 그대로 사용한다. 한 명을 선정할 때마다 해당 직업과 연령대의 누적 선정 건수를 갱신하고, 다음 후보는 `예측 확률 / ((1 + α × 직업 선정 수) × (1 + β × 연령대 선정 수))`가 높은 순서로 고른다. 감쇠 점수가 같으면 감쇠 전 순서를 따른다. `균형 모델 점수순`은 같은 모델에서 감쇠와 상한 없이 뽑은 비교 기준이다.

Train 내부 시간순 검증 3회에서 강도 81개 조합을 원본 행 순서와 시드 42로 각각 비교했다. 두 동점 처리 방식 모두에서 구간별 기존 스플라인 포착의 95% 또는 90% 이상을 유지하고 최대 연령대의 평균 비중이 커지지 않는 조합을 비교했다. 각 포착 기준에서 상위 두 직업의 평균 비중이 가장 낮은 조합을 선택했다. 95%와 90%는 내부 검증의 기준이며, 후반 Test는 시드 42로 평가했다.

| 정책 | 실제 가입 포착 | 상위 두 직업 비중 | 선정 0명인 직업 수 | 40~49세 선정 |
|---|---:|---:|---:|---:|
| 포착·쏠림 균형 | 247 | 87.6% | 4 | 4 |
| 균형 모델 점수순 | 252 | 95.6% | 1 | 2 |
| 직업·연령대 감쇠 95% (α=0.0005, β=0.0005) | 254 | 93.2% | 1 | 3 |
| 직업·연령대 감쇠 90% (α=0.004, β=0.0005) | 243 | 69.1% | 0 | 2 |

감쇠 90%는 연령대 상한 정책보다 선정 직업을 넓혔지만, 30세 미만 비중은 51.2%였고 40~49세는 2건만 선정됐다. [정책별 요약 CSV](results/campaign_selection_policy_summary.csv)에는 직업 HHI(직업별 선정 비중의 제곱합), 선정 0건인 셀의 비율(후보가 있는 셀 기준), 후보군과 선정군 사이의 총변동거리(TVD)를 함께 기록했다. [감쇠 강도 검증 CSV](results/campaign_penalty_validation.csv)에서 강도별 포착과 쏠림을 비교할 수 있다. 감쇠 정책의 히트맵은 [Tableau 정책 비교 CSV](results/tableau_selection_policy_comparison.csv)를 연결해 `model_name`에서 선택한다.

#### 연령대 감쇠 재검증

기존 검증에서 `keeps_age_share`는 최대 연령대의 평균 비중을 스플라인 기준과 비교했다. 81개 조합이 모두 통과해 직업 비중을 우선하는 선택 결과에는 영향을 주지 않았다. 40~49세 선정 결과를 확인해 두 조합을 고정한 뒤 같은 후반 Test에서 711명을 선정했다.

| 감쇠 설정 | 가입 포착 | 상위 두 직업 비중 | 최대 연령대 비중 | 40~49세 선정 / 포착 | 결합 TVD |
|---|---:|---:|---:|---:|---:|
| 기존 90% · α=0.004, β=0.0005 | 243 | 69.1% | 51.2% | 2 / 1 | 0.701 |
| 포착 우선 재검증 · α=0.0005, β=0.001 | 253 | 94.7% | 45.9% | 3 / 1 | 0.856 |
| 같은 강도 재검증 · α=β=0.004 | 249 | 64.7% | 35.3% | 28 / 12 | 0.635 |
| ILP 분산 강화 | 257 | 49.8% | 33.9% | 67 / 22 | 0.567 |

같은 강도 감쇠는 기존 90% 감쇠보다 가입 포착이 6건 늘면서 직업과 연령대 쏠림도 줄었다. ILP 분산 강화형과 비교하면 가입 포착은 8건, 40~49세 선정은 39건 적었다. [감쇠 검증 CSV](results/campaign_penalty_validation.csv)의 `min_mean_age_40_to_49_*` 열은 세 Train 검증 구간의 평균을 구한 뒤 두 동점 처리 결과 중 작은 값을 기록한다. 후반 Test 비교는 같은 자료를 반복해 사용한 탐색 결과다.

### 직업 상한과 연령대 상·하한을 함께 적용한 ILP

같은 균형 모델의 가입 확률 합계를 우선 최대화한다. 그 최적값을 유지하는 명단들에서 보조 점수 합계를 최대화하고, 마지막으로 원본 행 또는 시드 42 순위의 합이 가장 낮은 명단을 구한다. 직업과 연령대의 제약이 만드는 정수 유량 구조를 이용해 앞의 두 최적값을 선형 계획으로 구한다. 마지막 단계는 정수 계획으로 풀고, 총 선정 건수와 제약 및 두 최적값을 함께 검증한다.

Train 내부 검증에서 직업 상한 25·30·35%, 연령대 상한 30·35%, 연령대 하한 네 방식, 직업별 최소 1명 적용 여부를 조합해 48개 정책을 평가했다. 연령대 하한은 후보 비중의 0·25·50%를 예산에 곱해 내림하거나, 예산의 5%와 후보 비례 50% 하한 중 작은 쪽을 사용한다. 세 구간 중 하나라도 실행할 수 없는 정책은 대표 후보에서 제외한다.

두 동점 처리 방식 중 성과가 낮은 쪽을 기준으로 선택했다. 포착 우선형은 세 구간 각각에서 스플라인 포착의 95% 이상을 유지한 정책 중 결합 TVD가 가장 낮았다. 균형형은 평균 90% 및 구간별 최소 85% 포착 유지, 상위 두 직업 평균 60% 이하, 40~49세 평균 5% 이상을 만족한 정책 중 포착이 가장 많았다. 분산 강화형은 평균 85% 포착 유지, 상위 두 직업 평균 50% 이하, 50% 후보 비례 하한을 만족한 정책 중 결합 TVD가 가장 낮았다. 세 방식 모두 검증에서 최대 연령대의 평균 비중을 35% 이하로 제한했다.

| Test 정책 | 가입 포착 | 상위 두 직업 비중 | 최대 연령대 비중 | 40~49세 선정 / 포착 | 0명 직업 | 결합 TVD |
|---|---:|---:|---:|---:|---:|---:|
| 기존 35% 연령대 상한 | 247 | 87.6% | 34.9% | 4 / 1 | 4 | 0.787 |
| ILP 포착 우선 · 직업 30%, 연령 30%, 비례 하한 50% | 259 | 59.9% | 30.0% | 67 / 22 | 1 | 0.608 |
| ILP 포착·분산 균형 · 직업 35%, 연령 35%, 직업별 최소 1명 | 264 | 69.8% | 34.9% | 2 / 1 | 0 | 0.657 |
| ILP 분산 강화 · 직업 25%, 연령 35%, 비례 하한 50%, 직업별 최소 1명 | 257 | 49.8% | 33.9% | 67 / 22 | 0 | 0.567 |

균형형의 40~49세 선정은 Train 검증 평균 50명에서 Test 2명으로 줄었다. 이 정책은 검증에서 40~49세 비중 기준을 만족했지만 해당 연령대의 하한은 없었다. 비례 하한을 적용한 두 정책은 후반 Test에서 40~49세를 각각 67명 선정했다. 같은 Test를 여러 실험에서 사용했으므로 결과는 탐색적으로 해석한다.

[ILP 검증 CSV](results/campaign_ilp_validation.csv)는 구간별 선정 성과, 솔버 상태, 전체 후보의 포착·결합 TVD 파레토 경계 여부를 담는다. [정책별 요약 CSV](results/campaign_selection_policy_summary.csv)와 [Tableau 정책 비교 CSV](results/tableau_selection_policy_comparison.csv)에서 기존 정책과 ILP 결과를 비교할 수 있다.

### Tableau에서 ILP 포착 우선 대시보드 재현

1. MySQL Workbench의 쿼리 탭에서 SQL 파일 전체를 실행한다. 파일에 후반 Test 집계가 들어 있다. 마지막 쿼리에서 선정군 711건 중 가입 259건이 나오는지 확인한다. [ILP 대시보드 SQL](sql/tableau_campaign_ilp_capture.sql)
2. Tableau에서 MySQL에 연결하고 `bank_marketing.tableau_campaign_ilp_capture` 뷰를 선택한다.
3. 행에 `job`, 열에 `candidate_scope`와 `age_group`을 순서대로 놓는다. `candidate_scope`는 `scope_order`, `age_group`은 `age_order` 기준으로 오름차순 정렬한다. 마크 유형은 **사각형**, 레이블은 `ATTR(mark_label)`, 색상은 `AVG(subscription_rate)`로 설정한다.

선정 명단을 다시 계산해 뷰에 반영하려면 `campaign_model_data`를 준비하고 `python .\mysql_modeling.py --ilp-capture`를 실행한 뒤 선정 명단용 SQL을 실행한다. [선정 명단용 SQL](sql/tableau_campaign_ilp_capture_live.sql)

### 후속 A/B 테스트 설계

실제 캠페인에서는 같은 시기의 후보 고객을 두 그룹에 무작위로 배정한다. A군에는 `ILP 포착 우선`, B군에는 `ILP 분산 강화`를 적용한다. 두 그룹에 같은 예측 모델과 전화 예산 비율을 사용하고 동일한 기간 동안 가입을 관찰한다. 배정된 전체 고객 중 신규 가입한 비율을 주 지표로 비교한다. 전화 100건당 가입 건수와 직업·연령대별 선정 분포도 함께 집계한다.

### Tableau에서 선정 후보와 전체 후보 나란히 보기

1. `campaign_model_data`를 만든 뒤 프로젝트 루트에서 `python .\mysql_modeling.py --balanced`를 실행한다. 원본 CSV의 고객 변수로 학습한 점수와 동점 처리 순서를 `balanced_campaign_scores`에 저장한다.
2. Workbench에서 [Tableau용 SQL](sql/tableau_campaign_results.sql), [히트맵 SQL](sql/tableau_campaign_heatmap.sql)을 순서대로 실행한다. MySQL은 연령대별로 최대 248명을 남긴 뒤 전체 점수순으로 711명을 선정한다. 같은 점수에서는 보조 점수, 시드 42 순서로 정렬한다.
3. Tableau MySQL 연결에서 `tableau_campaign_heatmap`을 선택한다. `model_name` 단일 선택 필터에서 `job_age_balanced`를 고른다. `job`을 행에, `candidate_scope`, `age_group`을 순서대로 열에 놓는다. 열은 각각 `scope_order`, `age_order` 기준으로 오름차순 정렬한다.
4. 마크 유형은 **사각형**, 레이블은 `ATTR(mark_label)`, 색상은 `AVG(subscription_rate)`로 설정한다. `0 / 0`은 해당 집단에서 선정한 사람이 없는 셀이다. 기존 스플라인을 보려면 모델 필터에서 `job_age_spline`을 고른다.

## 데이터 출처

Moro, S., Rita, P., & Cortez, P. (2014). *Bank Marketing* [데이터셋]. UCI Machine Learning Repository. [DOI](https://doi.org/10.24432/C5K306)
