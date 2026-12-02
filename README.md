# 은행 정기예금 마케팅 타깃 분석

포르투갈 은행의 정기예금 캠페인 기록으로, 전화 예산이 제한됐을 때 어떤 기준이 실제 가입자를 더 많이 찾아내는지 비교했다. 작은 집단에서 관측한 가입률을 표본 수로 보정하면 선정 성과가 어떻게 달라지는지도 살펴봤다.

## 데이터와 평가

전체 41,188건은 이전 캠페인 결과별 가입률을 살펴보는 데 사용했다. 고객 선정 실험에서는 이전 캠페인 이력이 없는 35,563건을 원본 시간순으로 나눴다. 앞선 28,450건은 Train, 뒤의 7,113건은 Test다. 각 방식은 Train에서 기준을 만든 뒤 Test의 상위 10%를 내림한 711건을 선정한다. 실제 가입 기록은 선정 성과를 집계할 때 확인한다. [UCI Bank Marketing 데이터](https://archive.ics.uci.edu/dataset/222/bank+marketing)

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

## 다음 단계

MySQL에서 이전 캠페인 결과별 집계와 시간순 분할을 재현한다. Tableau에서는 전체 캠페인 현황과 711건 선정 명단에서 포착하거나 놓친 가입을 시각화한다.

## 데이터 출처

Moro, S., Rita, P., & Cortez, P. (2014). *Bank Marketing* [데이터셋]. UCI Machine Learning Repository. [DOI](https://doi.org/10.24432/C5K306)
