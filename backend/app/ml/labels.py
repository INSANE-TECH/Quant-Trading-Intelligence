# Quant Trading Intelligence - Label Construction (Prediction Target)

from __future__ import annotations
from typing import Optional, Tuple
from datetime import date, datetime
import numpy as np

from app.ml.config import DEFAULT_HORIZON, DEFAULT_UP_THRESHOLD, DEFAULT_DOWN_THRESHOLD


class PredictionTarget:
    """Constructs the 5-session-ahead price direction target.

    Target definition:
        Future_Return = (Close[t+5] / Close[t]) - 1

    - UP:   Future_Return > +0.01  (meaningfully higher than +1%)
    - DOWN: Future_Return < -0.01  (meaningfully lower than -1%)
    - NEUTRAL: Otherwise (within ±1% threshold over 5 sessions)

    Constraints:
    - Final 5 observations per instrument excluded (cannot fully observe target)
    - Uses instrument's original currency
    - No cross-instrument contamination
    - No future information used as input
    """

    def __init__(
        self,
        horizon: int = DEFAULT_HORIZON,
        up_threshold: float = DEFAULT_UP_THRESHOLD,
        down_threshold: float = DEFAULT_DOWN_THRESHOLD,
    ):
        self.horizon = horizon
        self.up_threshold = up_threshold
        self.down_threshold = down_threshold

    def compute_target(
        self,
        close_prices: np.ndarray,
        close_prices_future: np.ndarray,
    ) -> Optional[str]:
        """Compute the target label for a given observation.

        Parameters
        ----------
        close_prices : np.ndarray
            Current session's close price (Close[t]).
        close_prices_future : np.ndarray
            Close price at [t+horizon] session (Close[t+5]).

        Returns
        -------
        Optional[str]
            One of "UP", "DOWN", "NEUTRAL", or None if target cannot be observed.
        """
        if len(close_prices) == 0 or len(close_prices_future) == 0:
            return None

        current_close = float(close_prices[-1])
        future_close = float(close_prices_future[-1])

        if current_close == 0 or future_close == 0:
            return None

        future_return = (future_close / current_close) - 1.0

        if future_return > self.up_threshold:
            return "UP"
        elif future_return < self.down_threshold:
            return "DOWN"
        else:
            return "NEUTRAL"

    def get_horizon(self) -> int:
        """Return the prediction horizon in sessions."""
        return self.horizon

    def get_thresholds(self) -> Tuple[float, float]:
        """Return (up_threshold, down_threshold)."""
        return (self.up_threshold, self.down_threshold)


def construct_labels_from_series(
    close_series: np.ndarray,
    horizon: int = DEFAULT_HORIZON,
    up_threshold: float = DEFAULT_UP_THRESHOLD,
    down_threshold: float = DEFAULT_DOWN_THRESHOLD,
) -> Tuple[np.ndarray, np.ndarray]:
    """Construct target labels for all observations in a close price series.

    This function computes the 5-session-ahead target for every observation
    where the target can be fully observed. The last `horizon` observations
    per instrument will have label None (unobservable target).

    Parameters
    ----------
    close_series : np.ndarray
        Close prices sorted chronologically per instrument.
    horizon : int
        Prediction horizon in sessions (default 5).
    up_threshold : float
        Threshold for UP class (default 0.01 = +1%).
    down_threshold : float
        Threshold for DOWN class (default -0.01 = -1%).

    Returns
    -------
    Tuple[np.ndarray, np.ndarray]
        (labels_array, observable_mask) where:
        - labels_array: one of {0=UP, 1=DOWN, 2=NEUTRAL, 3=UNOBSERVABLE}
        - observable_mask: boolean array, True where label is observable
    """
    n = len(close_series)
    labels = np.full(n, 3, dtype=int)  # 3 = UNOBSERVABLE by default
    observable = np.zeros(n, dtype=bool)

    if n <= horizon:
        return labels, observable

    # Compute targets for observations where Close[t+horizon] exists
    # Observation at index i can observe target if i + horizon < n
    for i in range(n - horizon):
        current_close = float(close_series[i])
        future_close = float(close_series[i + horizon])

        if current_close == 0 or future_close == 0:
            continue  # Keep as UNOBSERVABLE

        future_return = (future_close / current_close) - 1.0

        if future_return > up_threshold:
            labels[i] = 0  # UP
        elif future_return < down_threshold:
            labels[i] = 1  # DOWN
        else:
            labels[i] = 2  # NEUTRAL
        observable[i] = True

    return labels, observable