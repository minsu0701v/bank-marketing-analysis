"""Score candidate features using only labels from the training period."""

from fractions import Fraction

from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, SplineTransformer

FEATURE_SETS = {
    "직업 + 연령대": ["job", "age_group"],
    "직업 + 혼인 + 교육 + 개인대출": ["job", "marital", "education", "loan"],
}


def product_scores(train, candidates):
    """Multiply marginal training rates. Fractions preserve exact score ties."""
    scores = [Fraction(1)] * len(candidates)
    for feature in candidates.columns:
        counts = train.groupby(feature, observed=True)["subscribed"].agg(["sum", "size"])
        rates = {
            category: Fraction(int(yes), int(total))
            for category, yes, total in counts.itertuples()
        }
        scores = [
            score * rates.get(value, 0)
            for score, value in zip(scores, candidates[feature])
        ]
    return scores


def logistic_scores(train, candidates):
    model = make_pipeline(
        OneHotEncoder(handle_unknown="ignore"),
        LogisticRegression(C=1.0, solver="lbfgs", max_iter=1000),
    )
    model.fit(train[candidates.columns], train["subscribed"])
    return model.decision_function(candidates)


def fit_age_spline(train, categorical_features=("job",)):
    categories = list(categorical_features)
    transforms = []
    if categories:
        name = "job" if categories == ["job"] else "categories"
        transforms.append((name, OneHotEncoder(handle_unknown="ignore"), categories))
    transforms.append(("age", SplineTransformer(
        n_knots=4, degree=3, knots="uniform", extrapolation="constant", include_bias=False
    ), ["age"]))
    inputs = ColumnTransformer(transforms)
    model = make_pipeline(inputs, LogisticRegression(C=1.0, solver="lbfgs", max_iter=1000))
    return model.fit(train[[*categories, "age"]], train["subscribed"])
