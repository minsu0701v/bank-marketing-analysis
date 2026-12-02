"""Load the campaign CSV and preserve its chronological row order."""

import os
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = "bank-additional-full.csv"
AGE_EDGES = [0, 30, 40, 50, 60, float("inf")]
AGE_GROUPS = ["<30", "30-39", "40-49", "50-59", "60+"]


def load_campaign():
    configured_path = os.getenv("BANK_MARKETING_CSV")
    if configured_path:
        path = Path(configured_path).expanduser()
    else:
        locations = [Path.cwd(), PROJECT_ROOT, Path.home() / "Desktop"]
        path = next(
            (folder / DATA_FILE for folder in locations if (folder / DATA_FILE).is_file()),
            locations[-1] / DATA_FILE,
        )
    if not path.is_file():
        raise FileNotFoundError(
            f"{path} 파일을 찾을 수 없습니다. BANK_MARKETING_CSV에 CSV 경로를 지정하세요."
        )
    return pd.read_csv(path, sep=";")


def chronological_split(raw):
    """Filter to records without campaign history, then take the earliest 80%."""
    cohort = raw.loc[raw["poutcome"].eq("nonexistent")].copy()
    cohort["age_group"] = pd.cut(cohort["age"], AGE_EDGES, labels=AGE_GROUPS, right=False)
    cohort["subscribed"] = cohort["y"].eq("yes").astype(int)
    split = len(cohort) * 4 // 5
    return cohort.iloc[:split], cohort.iloc[split:]


def training_split_points(train):
    return [len(train) * step // 5 for step in (2, 3, 4, 5)]


def top_tenth(records):
    return len(records) // 10
