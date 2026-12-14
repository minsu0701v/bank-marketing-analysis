# 은행 정기예금 마케팅 타깃 분석

전화 예산이 711건이라면 가입할 가능성이 높은 고객을 찾으면서 특정 직업이나 연령대에 전화가 몰리는 현상을 줄일 수 있을까? 포르투갈 은행의 정기예금 캠페인 기록으로 비교했다.

## 711명을 선정했을 때

후반 Test 후보 7,113명에서 정책마다 711명을 뽑았다. 가입 포착은 그중 실제 가입 기록이 있는 고객 수다. 기준선은 직업과 나이 스플라인을 사용한 로지스틱 회귀다.

| 선정 정책 | 실제 가입 포착 | 상위 두 직업 비중 | 40~49세 선정 |
|---|---:|---:|---:|
| 기존 스플라인 | 255건 | 95.4% | 0명 |
| ILP 포착·분산 균형 | 264건 | 69.8% | 2명 |
| ILP 포착 우선 | 259건 | 59.9% | 67명 |

가입을 가장 많이 포착한 균형형은 40~49세를 Train 검증에서 평균 50명 선정했다. 후반 Test에서는 2명으로 줄었다. **대표 정책은 `ILP 포착 우선`으로 골랐다.** 연령대별로 후보 비중에 비례해 최소 선정 인원을 정하는 정책이다. 40~49세에서 선정한 67명 중 22명이 실제 가입했다. 같은 후반 Test를 여러 실험에 사용했으므로 결과는 탐색적으로 해석한다.

[대시보드 HTML](results/campaign-dashboard.html)을 내려받아 브라우저에서 열면 정책별 선정군과 전체 후보의 직업·연령대 분포를 볼 수 있다. [정책별 결과 CSV](results/campaign_selection_policy_summary.csv)

## 실행

1. [UCI Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing)의 `bank-additional.zip`에서 `bank-additional-full.csv`를 꺼내 프로젝트 루트에 둔다.
2. Python 3.12에서 `python -m pip install -r requirements.txt`로 의존성을 설치하고 [메인 노트북](logistic_regression.ipynb)을 실행한다. CSV가 다른 곳에 있으면 `BANK_MARKETING_CSV`에 경로를 지정한다.

- [실험 기록과 노트북](docs/campaign-experiments.md)
- [MySQL·Tableau 재현 절차](docs/mysql-tableau.md)

## 데이터 출처

Moro, S., Rita, P., & Cortez, P. (2014). *Bank Marketing* [데이터셋]. UCI Machine Learning Repository. [DOI](https://doi.org/10.24432/C5K306)
