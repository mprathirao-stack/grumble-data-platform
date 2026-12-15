"""Which complaints will get a late response (#40).

The CFPB records whether a company answered within 15 days. About 0.5% of complaints are late, and
lateness comes in episodes: a company falls behind for a few months. The model predicts, when a
complaint is sent to the company, whether its answer will be late.

What it may use is only what is known at that moment: the company, product, sub-product, issue,
sub-issue, state, how it was submitted, the older-American and servicemember tags, the days until
it was sent and the weekday, and the company's late rate over the three months ending two months
before (whose outcomes are all known by then). Nothing written later (the company's response,
relief, a dispute) is an input. Complaints still in progress are left out: their on-time flag is
provisional ("yes" for every one of them).

Periods are whole months, worked out from the newest month whose outcomes are final (under 1% still
in progress), so the evaluation moves with the data:

- test: the newest four final months;
- validation: the four months before, where the number of trees is chosen (early stopping on
  average precision) and every design choice was compared;
- training: the four months before validation, to choose the trees; then, for the test, the four
  months before the test (validation's), retrained with that number of trees.

The baseline is the simplest rule using the same information: a complaint's risk is its company's
recent late rate. The model has to beat it on the test months.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from itertools import pairwise
from typing import Any

import duckdb
import lightgbm as lgb
import numpy as np
import polars as pl
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from grumble import drift

MONTHS = 4  # months in each of the training, validation and test periods
FINAL_BELOW = 0.01  # a month's outcomes are final when under 1% of its complaints are in progress
SMOOTHING = 50  # complaints' worth of the overall rate added to a company's recent rate
CATEGORIES = ("company", "family", "product", "sub_product", "issue", "sub_issue", "state", "via")
NUMBERS = ("older", "servicemember", "days_to_company", "weekday")
MIN_CATEGORY = {"company": 50}  # a value is kept with at least this many training complaints ...
DEFAULT_MIN = 200  # ... or this many for the other categories; rarer values share one code
PARAMS: dict[str, Any] = {
    "objective": "binary",
    "metric": "average_precision",
    "learning_rate": 0.05,
    "num_leaves": 63,
    "min_data_in_leaf": 200,
    "cat_smooth": 50,
    "cat_l2": 10,
    "max_cat_to_onehot": 8,
    "feature_fraction": 0.9,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "seed": 7,
    "num_threads": 4,
    "deterministic": True,  # the same data and settings give the same model
    "force_row_wise": True,
    "verbose": -1,
}
MAX_TREES = 2000
EARLY_STOP = 50
RISK_BANDS = (0.0, 0.001, 0.005, 0.02, 0.05, 0.2, 0.5, 1.0)
# where the drift check splits each number (see `drift`)
DRIFT_EDGES: dict[str, list[float]] = {
    "older": [0.5],
    "servicemember": [0.5],
    "days_to_company": [0.5, 1.5, 3.5, 7.5, 14.5],  # 0, 1, 2-3, 4-7, 8-14, 15 or more
    "weekday": [1.5, 2.5, 3.5, 4.5, 5.5, 6.5],
    "recent_rate": list(RISK_BANDS[1:-1]),
    "recent_n": [1, 10, 100, 1_000, 10_000, 100_000],
    "risk": list(RISK_BANDS[1:-1]),
}


def settings() -> dict[str, Any]:
    """Every setting a run depends on, for the experiment log."""
    return {
        **{f"lgb.{k}": v for k, v in PARAMS.items()},
        "months": MONTHS,
        "final_below": FINAL_BELOW,
        "smoothing": SMOOTHING,
        "min_category": f"company {MIN_CATEGORY['company']}, others {DEFAULT_MIN}",
        "max_trees": MAX_TREES,
        "early_stop": EARLY_STOP,
        "inputs": ", ".join([*CATEGORIES, *NUMBERS, "recent_rate", "recent_n"]),
    }


def add_months(d: date, n: int) -> date:
    m = d.year * 12 + d.month - 1 + n
    return date(m // 12, m % 12 + 1, 1)


@dataclass(frozen=True)
class Periods:
    train: tuple[date, date]  # [start, end) for choosing the trees
    validation: tuple[date, date]
    test: tuple[date, date]

    @classmethod
    def ending(cls, last_final: date) -> Periods:
        """The three periods, the test ending with the month `last_final` (its first day)."""
        end = add_months(last_final, 1)
        test = (add_months(end, -MONTHS), end)
        validation = (add_months(test[0], -MONTHS), test[0])
        train = (add_months(validation[0], -MONTHS), validation[0])
        return cls(train, validation, test)


def last_final_month(con: duckdb.DuckDBPyConnection) -> date | None:
    """The newest month whose outcomes are final, with every month before it final too."""
    rows = con.sql(
        """
        select date_trunc('month', date_received)::date, avg(is_in_progress::int)
        from gold.fct_complaints group by 1 order by 1
        """
    ).fetchall()
    last = None
    for month, in_progress in rows:
        if in_progress >= FINAL_BELOW:
            break
        last = month
    return last


def complaints(
    con: duckdb.DuckDBPyConnection, start: date, end: date, final_only: bool = True
) -> pl.DataFrame:
    """Complaints received in [start, end), with their inputs and outcome (`late`). Only those
    with a final outcome, unless `final_only` is False (for scoring new complaints)."""
    return con.sql(
        """
        with company_month as (
            select company_key, date_trunc('month', date_received) as month, count(*) as n,
                count(*) filter (where not is_timely) as late
            from gold.fct_complaints where not is_in_progress group by all
        ),
        recent as (  -- months M-4 to M-2: their outcomes are known by month M
            select a.company_key, a.month, sum(b.n) as recent_n, sum(b.late) as recent_late
            from company_month a join company_month b
                on a.company_key = b.company_key
                and b.month between a.month - interval 4 month and a.month - interval 2 month
            group by all
        )
        select f.complaint_id, f.date_received, f.is_in_progress as in_progress,
            f.company_key as company, p.product_family as family, p.product,
            f.sub_product, f.issue, f.sub_issue, f.state, f.submitted_via as via,
            f.is_older_american::int as older, f.is_servicemember::int as servicemember,
            least(f.days_to_company, 30) as days_to_company,
            dayofweek(f.date_received) as weekday,
            coalesce(r.recent_n, 0) as recent_n, coalesce(r.recent_late, 0) as recent_late,
            (not f.is_timely)::int as late
        from gold.fct_complaints f
        join gold.dim_product p using (product_key)
        left join recent r
            on r.company_key = f.company_key and r.month = date_trunc('month', f.date_received)
        where (not f.is_in_progress or not ?) and f.date_received >= ? and f.date_received < ?
        order by f.complaint_id  -- a fixed order, so training is repeatable
        """,
        params=[final_only, start, end],
    ).pl()


def recent_rate(frame: pl.DataFrame, overall: float) -> np.ndarray:
    """The company's recent late rate, pulled toward the overall rate when it had few complaints."""
    rate = (frame["recent_late"] + SMOOTHING * overall) / (frame["recent_n"] + SMOOTHING)
    return rate.to_numpy().astype(np.float64)


class Encoder:
    """Category values as integer codes learned from the training months; rare or unseen values
    share one code."""

    def __init__(self, train: pl.DataFrame):
        labels = train["late"].to_numpy()
        self.overall = float(labels.mean()) if len(labels) else 0.0
        self.codes: dict[str, dict[str, int]] = {}
        for column in CATEGORIES:
            counts = train.group_by(column).len().drop_nulls(column)
            keep = counts.filter(pl.col("len") >= MIN_CATEGORY.get(column, DEFAULT_MIN))
            self.codes[column] = {v: i for i, v in enumerate(sorted(keep[column].to_list()))}

    @classmethod
    def from_state(cls, state: dict[str, Any]) -> Encoder:
        """The encoder a logged run saved with `state`."""
        encoder = cls.__new__(cls)
        encoder.overall = float(state["overall"])
        encoder.codes = {k: dict(v) for k, v in state["codes"].items()}
        return encoder

    def state(self) -> dict[str, Any]:
        """What scoring new complaints needs besides the trees: the codes and the overall rate."""
        return {"overall": self.overall, "smoothing": SMOOTHING, "codes": self.codes}

    @property
    def names(self) -> list[str]:
        return [*CATEGORIES, *NUMBERS, "recent_rate", "recent_n"]

    def matrix(self, frame: pl.DataFrame) -> np.ndarray:
        columns = []
        for column in CATEGORIES:
            codes = self.codes[column]
            coded = frame[column].replace_strict(codes, default=len(codes), return_dtype=pl.Int32)
            coded = coded.fill_null(len(codes))  # a blank value shares the rare values' code
            columns.append(coded.to_numpy().astype(np.float64))
        for column in NUMBERS:
            columns.append(frame[column].fill_null(0).to_numpy().astype(np.float64))
        columns.append(recent_rate(frame, self.overall))
        columns.append(frame["recent_n"].to_numpy().astype(np.float64))
        return np.column_stack(columns)


def dataset(encoder: Encoder, frame: pl.DataFrame, reference: lgb.Dataset | None = None):
    return lgb.Dataset(
        encoder.matrix(frame),
        frame["late"].to_numpy(),
        feature_name=encoder.names,
        categorical_feature=list(range(len(CATEGORIES))),
        reference=reference,
        free_raw_data=False,
    )


def choose_trees(train: pl.DataFrame, validation: pl.DataFrame) -> tuple[int, float]:
    """The number of trees with the best validation average precision, and that precision."""
    encoder = Encoder(train)
    fitted = dataset(encoder, train)
    model = lgb.train(
        PARAMS,
        fitted,
        MAX_TREES,
        valid_sets=[dataset(encoder, validation, reference=fitted)],
        callbacks=[lgb.early_stopping(EARLY_STOP, verbose=False)],
    )
    best = float(model.best_score["valid_0"]["average_precision"])
    return max(int(model.best_iteration), 1), round(best, 4)


def fit(train: pl.DataFrame, trees: int) -> tuple[lgb.Booster, Encoder]:
    encoder = Encoder(train)
    return lgb.train(PARAMS, dataset(encoder, train), trees), encoder


def scores(late: np.ndarray, risk: np.ndarray) -> dict[str, float]:
    """How well a risk score ranks and how honest its probabilities are."""
    order = np.argsort(-risk, kind="stable")
    top = order[: max(len(risk) // 100, 1)]
    return {
        "average_precision": round(float(average_precision_score(late, risk)), 4),
        "auc": round(float(roc_auc_score(late, risk)), 4),
        "brier": round(float(brier_score_loss(late, risk)), 6),
        "precision_top_1pct": round(float(late[top].mean()), 4),
        "recall_top_1pct": round(float(late[top].sum() / late.sum()), 4),
        "mean_risk": round(float(risk.mean()), 5),
    }


def reliability(late: np.ndarray, risk: np.ndarray) -> list[dict[str, Any]]:
    """Complaints grouped by predicted risk: how many, the mean prediction and the actual rate."""
    bands = []
    for low, high in pairwise(RISK_BANDS):
        inside = (risk >= low) & ((risk < high) if high < 1 else (risk <= high))
        if inside.any():
            bands.append(
                {
                    "low": low,
                    "high": high,
                    "complaints": int(inside.sum()),
                    "predicted": round(float(risk[inside].mean()), 4),
                    "actual": round(float(late[inside].mean()), 4),
                }
            )
    return bands


def fit_calibration(late: np.ndarray, risk: np.ndarray) -> dict[str, list[float]]:
    """A monotone map from the model's risk to the late rate seen at that risk (isotonic
    regression), stored as the points between which it is linear."""
    fitted = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(risk, late)
    return {
        "x": [float(v) for v in fitted.X_thresholds_],
        "y": [float(v) for v in fitted.y_thresholds_],
    }


def calibrate(calibration: dict[str, list[float]], risk: np.ndarray) -> np.ndarray:
    return np.interp(risk, calibration["x"], calibration["y"])


def check_calibration(test: pl.DataFrame, late: np.ndarray, risk: np.ndarray) -> dict[str, Any]:
    """Fit the calibration on all test months but the last, and check it on the last."""
    month = test["date_received"].dt.truncate("1mo").to_numpy()
    last = month == month.max()
    calibration = fit_calibration(late[~last], risk[~last])
    after = calibrate(calibration, risk[last])
    return {
        "fitted_on_complaints": int((~last).sum()),
        "checked_on": str(month.max())[:7],
        "checked_on_complaints": int(last.sum()),
        "brier_before": round(float(brier_score_loss(late[last], risk[last])), 6),
        "brier_after": round(float(brier_score_loss(late[last], after)), 6),
        "reliability_before": reliability(late[last], risk[last]),
        "reliability_after": reliability(late[last], after),
    }


def reference(encoder: Encoder, train: pl.DataFrame, risk: np.ndarray) -> dict[str, Any]:
    """How the training months' inputs, and the test months' calibrated risks, were spread: what
    the daily drift check compares new complaints with."""
    matrix = encoder.matrix(train)
    spec: dict[str, Any] = {}
    for i, name in enumerate(encoder.names):
        if name in CATEGORIES:
            spec[name] = drift.category_spec(matrix[:, i], len(encoder.codes[name]))
        else:
            spec[name] = drift.numeric_spec(matrix[:, i], DRIFT_EDGES[name])
    spec["risk"] = drift.numeric_spec(risk, DRIFT_EDGES["risk"])
    return spec


def iso(period: tuple[date, date]) -> dict[str, str]:
    return {"from": period[0].isoformat()[:7], "to": add_months(period[1], -1).isoformat()[:7]}


@dataclass(frozen=True)
class Trained:
    result: dict[str, Any]  # the periods, settings and scores, as written to late_response.json
    model: lgb.Booster  # trained on the validation months, as scored on the test months
    encoder: Encoder
    calibration: dict[str, list[float]]  # fitted on all the test months, for scoring new ones
    reference: dict[str, Any]  # the spread of each input and of the risk, for the drift check


def evaluate(con: duckdb.DuckDBPyConnection) -> dict[str, Any] | None:
    """The periods and test scores of `train_and_test`, or None (the sample)."""
    trained = train_and_test(con)
    return None if trained is None else trained.result


def train_and_test(con: duckdb.DuckDBPyConnection) -> Trained | None:
    """Choose the trees on validation, retrain on the months before the test, score the test
    months against the baseline. None when there are too few final months (the sample)."""
    last = last_final_month(con)
    if last is None:
        return None
    periods = Periods.ending(last)
    frames = {
        name: complaints(con, *getattr(periods, name)) for name in ("train", "validation", "test")
    }
    if any(f.height == 0 or f["late"].sum() == 0 for f in frames.values()):
        return None
    trees, validation_ap = choose_trees(frames["train"], frames["validation"])
    model, encoder = fit(frames["validation"], trees)
    test = frames["test"]
    late = test["late"].to_numpy()
    risk = np.asarray(model.predict(encoder.matrix(test)), dtype=np.float64)
    baseline = recent_rate(test, encoder.overall)
    calibration = fit_calibration(late, risk)
    gain = dict(zip(encoder.names, model.feature_importance("gain"), strict=True))
    total = sum(gain.values()) or 1.0
    result = {
        "periods": {name: iso(getattr(periods, name)) for name in ("train", "validation", "test")},
        "trees": trees,
        "validation_average_precision": validation_ap,
        "test": {
            "complaints": len(late),
            "late": int(late.sum()),
            "model": scores(late, risk),
            "baseline": scores(late, baseline),
            "reliability": {
                "model": reliability(late, risk),
                "baseline": reliability(late, baseline),
            },
        },
        "calibration": check_calibration(test, late, risk),
        "importance": {
            k: round(float(v / total), 3) for k, v in sorted(gain.items(), key=lambda kv: -kv[1])
        },
    }
    spread = reference(encoder, frames["validation"], calibrate(calibration, risk))
    return Trained(result, model, encoder, calibration, spread)
