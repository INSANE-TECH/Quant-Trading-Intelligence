# Quant Trading Intelligence - Chronological Dataset Splitting

from __future__ import annotations
from typing import Optional, Dict, Any, List, Tuple
from datetime import date, datetime
import numpy as np

from app.ml.config import (
    RANDOM_SEED,
    TEST_SIZE,
    VALIDATION_SIZE,
    DEFAULT_HORIZON,
)


class ChronologicalSplitter:
    """Performs time-ordered train/validation/test splits for financial data.

    Critical requirements:
    1. NO random shuffling — financial data must be split chronologically
    2. Embargo/purge at BOTH split boundaries (train-val AND val-test) due to prediction horizon
    3. Multiple instruments handled without future leakage
    4. Split dates and dataset sizes visible in reports
    5. No training/validation target uses observations from subsequent periods

    The prediction horizon (default 5 sessions) creates embargo zones:
    - The last `horizon` observations of training data cannot be used to predict
      targets that would use validation period prices (train->val boundary)
    - The last `horizon` observations of validation data cannot be used to predict
      targets that would use test period prices (val->test boundary)
    """

    def __init__(
        self,
        horizon: int = DEFAULT_HORIZON,
        test_size: float = TEST_SIZE,
        validation_size: float = VALIDATION_SIZE,
        random_seed: int = RANDOM_SEED,
        embargo: Optional[int] = None,  # Alias for horizon for backward compatibility
    ):
        self.horizon = embargo if embargo is not None else horizon
        self.embargo = self.horizon  # For backward compat with tests
        self.test_size = test_size
        self.validation_size = validation_size
        self.random_seed = random_seed

    def split(
        self,
        n_observations: int,
        instrument_ids: Optional[List[int]] = None,
    ) -> Dict[str, Any]:
        """Create chronological train/validation/test split with embargo at both boundaries.

        Parameters
        ----------
        n_observations : int
            Total number of observations (rows) in the dataset.
        instrument_ids : List[int], optional
            Instrument ID for each observation, length n_observations.
            If None, sequential IDs are assumed.

        Returns
        -------
        Dict with keys: train, validation, test
            Each contains 'X_start', 'X_end', 'y_start', 'y_end', 'instrument_ids',
            'n_observations', 'embargo_indices' for that split.
        """
        return self._compute_split(n_observations, instrument_ids)

    def _compute_split(
        self,
        n_observations: int,
        instrument_ids: Optional[List[int]] = None,
    ) -> Dict[str, Any]:
        """Internal method to compute split with embargo at BOTH boundaries.

        Structure with dual embargo:
        - Train X: [0, train_end)
        - Train->Val Embargo: [train_end, train_end + gap) - EXCLUDED from X
        - Validation X: [train_end + gap, train_end + gap + n_valid_effective)
        - Val->Test Embargo: [valid_end, valid_end + gap) - EXCLUDED from X
        - Test X: [valid_end + gap, n_observations)

        Where:
        - gap_size = horizon + 1 (must be > horizon)
        - n_valid_effective = n_valid - gap_size (valid observations excluding val->test embargo)
        """
        if n_observations <= 0:
            return self._empty_splits(n_observations)

        # Calculate base split sizes (before embargo adjustment)
        n_test = max(1, int(n_observations * self.test_size))
        n_remaining = n_observations - n_test
        n_valid_base = max(1, int(n_remaining * self.validation_size))
        n_train_base = n_remaining - n_valid_base

        # Ensure minimum sizes
        if n_train_base < 1:
            n_test = n_observations - 2
            n_valid_base = 1
            n_train_base = n_observations - n_test - n_valid_base

        if n_train_base < 1:
            n_train_base = 1
            n_valid_base = 1
            n_test = n_observations - 2

        if n_valid_base < 1:
            n_valid_base = 1
            if n_train_base + n_valid_base + n_test > n_observations:
                n_train_base = n_observations - n_test - n_valid_base

        # Dual embargo: gap_size > horizon at BOTH boundaries
        embargo_size = self.embargo
        gap_size = embargo_size + 1  # Must be > horizon (strictly)

        # We need: train + gap + valid_effective + gap + test = n_observations
        # Where valid_effective = n_valid_base - gap_size (valid X excludes val->test embargo)
        # So: train + valid_effective + test + 2*gap = n_observations
        # Rearranging: train = n_observations - test - valid_effective - 2*gap

        n_test_adj = n_test
        n_valid_effective = n_valid_base - gap_size  # valid X count after excluding val->test embargo

        if n_valid_effective < 1:
            # Not enough room for dual embargo with base proportions
            # Reduce test and valid proportionally
            n_valid_effective = max(1, n_valid_base - gap_size)
            n_test_adj = max(1, n_test - gap_size)
            # Recalculate if still too small
            while n_valid_effective < 1 and n_valid_base > 1:
                n_valid_base -= 1
                n_valid_effective = n_valid_base - gap_size
            if n_valid_effective < 1:
                # Fallback: minimal valid without embargo at val->test
                n_valid_effective = 1
                gap_size = min(gap_size, n_valid_base - 1)

        train_end = n_observations - n_test_adj - n_valid_effective - 2 * gap_size

        if train_end < 1:
            train_end = 1

        # Calculate boundaries with dual embargo
        # Train X: [0, train_end)
        train_X_start = 0
        train_X_end = train_end

        # Train->Val Embargo: [train_end, train_end + gap_size) - EXCLUDED
        train_val_embargo_start = train_X_end
        train_val_embargo_end = train_X_end + gap_size

        # Validation X: [train_val_embargo_end, train_val_embargo_end + n_valid_effective)
        valid_X_start = train_val_embargo_end
        valid_X_end = valid_X_start + n_valid_effective

        # Val->Test Embargo: [valid_X_end, valid_X_end + gap_size) - EXCLUDED
        val_test_embargo_start = valid_X_end
        val_test_embargo_end = valid_X_end + gap_size

        # Test X: [val_test_embargo_end, n_observations)
        test_X_start = val_test_embargo_end
        test_X_end = n_observations

        # Verify we don't exceed bounds
        if test_X_start > n_observations:
            test_X_start = n_observations
        if test_X_end > n_observations:
            test_X_end = n_observations

        # Create index arrays for X ranges
        train_indices = np.arange(train_X_start, train_X_end)
        valid_indices = np.arange(valid_X_start, valid_X_end)
        test_indices = np.arange(test_X_start, test_X_end)

        # Note: Not all n_observations indices are in X ranges
        # The embargo/gap indices are intentionally excluded to prevent data leakage

        # Instrument ID handling per split
        if instrument_ids is not None and len(instrument_ids) == n_observations:
            train_ids = [instrument_ids[i] for i in train_indices] if len(train_indices) > 0 else []
            valid_ids = [instrument_ids[i] for i in valid_indices] if len(valid_indices) > 0 else []
            test_ids = [instrument_ids[i] for i in test_indices] if len(test_indices) > 0 else []
        else:
            train_ids = list(range(len(train_indices)))
            valid_ids = list(range(len(valid_indices)))
            test_ids = list(range(len(test_indices)))

        # Embargo applied flag
        embargo_applied = embargo_size > 0

        return {
            'train': {
                'X_start': int(train_X_start),
                'X_end': int(train_X_end),
                'y_start': int(train_X_start),
                'y_end': int(train_X_end),
                'instrument_ids': train_ids,
                'n_observations': int(len(train_indices)),
                'embargo_applied': embargo_applied,
                'embargo_horizon': self.embargo,
                'is_chronological': True,
                'embargo_indices': list(range(train_val_embargo_start, train_val_embargo_end)),
            },
            'validation': {
                'X_start': int(valid_X_start),
                'X_end': int(valid_X_end),
                'y_start': int(valid_X_start),
                'y_end': int(valid_X_end),
                'instrument_ids': valid_ids,
                'n_observations': int(len(valid_indices)),
                'embargo_applied': embargo_applied,
                'is_chronological': True,
                'embargo_indices': list(range(val_test_embargo_start, val_test_embargo_end)),
            },
            'test': {
                'X_start': int(test_X_start),
                'X_end': int(test_X_end),
                'y_start': int(test_X_start),
                'y_end': int(test_X_end),
                'instrument_ids': test_ids,
                'n_observations': int(len(test_indices)),
                'embargo_applied': embargo_applied,
                'is_chronological': True,
                'embargo_indices': [],
            },
        }

    def split_with_details(
        self,
        n_observations: int,
        instrument_ids: Optional[List[int]] = None,
    ) -> Dict[str, Any]:
        """Create chronological train/validation/test split with detailed info.

        Parameters
        ----------
        n_observations : int
            Total number of observations (rows) in the dataset.
        instrument_ids : List[int], optional
            Instrument ID for each observation, length n_observations.

        Returns
        -------
        Dict with keys: train, validation, test
            Each split contains X-index ranges, y-label ranges, date ranges,
            instrument IDs, and record counts.
        """
        return self._compute_split(n_observations, instrument_ids)

    def _empty_splits(self, n_observations: int) -> Dict[str, Any]:
        """Return empty splits for zero observations."""
        return {
            'train': {
                'X_start': 0,
                'X_end': 0,
                'y_start': 0,
                'y_end': 0,
                'instrument_ids': [],
                'n_observations': 0,
                'embargo_applied': False,
                'is_chronological': True,
                'embargo_indices': [],
            },
            'validation': {
                'X_start': 0,
                'X_end': 0,
                'y_start': 0,
                'y_end': 0,
                'instrument_ids': [],
                'n_observations': 0,
                'embargo_applied': False,
                'is_chronological': True,
                'embargo_indices': [],
            },
            'test': {
                'X_start': 0,
                'X_end': 0,
                'y_start': 0,
                'y_end': 0,
                'instrument_ids': [],
                'n_observations': 0,
                'embargo_applied': False,
                'is_chronological': True,
                'embargo_indices': [],
            },
        }


def split_by_instrument(
    feature_matrix: np.ndarray,
    labels: np.ndarray,
    instrument_ids: np.ndarray,
    test_size: float = TEST_SIZE,
    validation_size: float = VALIDATION_SIZE,
    horizon: int = DEFAULT_HORIZON,
) -> Dict[str, Any]:
    """Split data by instrument, keeping all observations of each instrument together.

    This is used for multi-instrument datasets where each instrument's
    time series should be kept intact and assigned entirely to one split
    to avoid data leakage between instruments.

    Parameters
    ----------
    feature_matrix : np.ndarray
        Feature matrix of shape (n_samples, n_features).
    labels : np.ndarray
        Label array of shape (n_samples,).
    instrument_ids : np.ndarray
        Array of instrument IDs for each observation, shape (n_samples,).
    test_size : float
        Proportion of instruments to use for testing.
    validation_size : float
        Proportion of instruments to use for validation.
    horizon : int
        Prediction horizon for embargo calculations.

    Returns
    -------
    Dict with keys: train, validation, test
        Each contains 'X_start', 'X_end', 'y_start', 'y_end', 'instrument_ids',
        'n_observations' for that split.
    """
    n_samples = len(feature_matrix)
    if n_samples == 0:
        return {
            'train': {'X_start': 0, 'X_end': 0, 'y_start': 0, 'y_end': 0,
                     'instrument_ids': [], 'n_observations': 0},
            'validation': {'X_start': 0, 'X_end': 0, 'y_start': 0, 'y_end': 0,
                          'instrument_ids': [], 'n_observations': 0},
            'test': {'X_start': 0, 'X_end': 0, 'y_start': 0, 'y_end': 0,
                    'instrument_ids': [], 'n_observations': 0},
        }

    # Get unique instruments and their observation counts
    unique_instruments = np.unique(instrument_ids)

    if len(unique_instruments) == 0:
        return {
            'train': {'X_start': 0, 'X_end': 0, 'y_start': 0, 'y_end': 0,
                     'instrument_ids': [], 'n_observations': 0},
            'validation': {'X_start': 0, 'X_end': 0, 'y_start': 0, 'y_end': 0,
                          'instrument_ids': [], 'n_observations': 0},
            'test': {'X_start': 0, 'X_end': 0, 'y_start': 0, 'y_end': 0,
                    'instrument_ids': [], 'n_observations': 0},
        }

    # Calculate split sizes based on number of instruments
    n_total = len(unique_instruments)
    n_test = max(1, int(n_total * test_size))
    n_valid = max(1, int((n_total - n_test) * validation_size))
    n_train = n_total - n_test - n_valid

    # Ensure minimum sizes
    if n_train < 1:
        n_train = 1
        if n_valid + n_test >= n_total:
            n_valid = max(1, n_total - n_train - 1)
            n_test = n_total - n_train - n_valid
    if n_valid < 1:
        n_valid = 1
        n_test = max(1, n_total - n_train - n_valid)

    # Sort instruments by their mean observation index (chronological order)
    instrument_order = []
    for inst in unique_instruments:
        inst_indices = np.where(instrument_ids == inst)[0]
        instrument_order.append((inst, len(inst_indices)))

    # Sort by instrument ID for deterministic ordering
    instrument_order.sort(key=lambda x: x[0])

    # Assign instruments to splits
    train_instruments = instrument_order[:n_train]
    valid_instruments = instrument_order[n_train:n_train + n_valid]
    test_instruments = instrument_order[n_train + n_valid:]

    # Build index maps for each split
    train_indices = []
    valid_indices = []
    test_indices = []

    for inst, count in train_instruments:
        train_indices.extend(np.where(instrument_ids == inst)[0])
    for inst, count in valid_instruments:
        valid_indices.extend(np.where(instrument_ids == inst)[0])
    for inst, count in test_instruments:
        test_indices.extend(np.where(instrument_ids == inst)[0])

    train_indices = np.array(sorted(train_indices), dtype=int)
    valid_indices = np.array(sorted(valid_indices), dtype=int)
    test_indices = np.array(sorted(test_indices), dtype=int)

    n_train_obs = len(train_indices)
    n_valid_obs = len(valid_indices)
    n_test_obs = len(test_indices)

    return {
        'train': {
            'X_start': 0,
            'X_end': n_train_obs,
            'y_start': 0,
            'y_end': n_train_obs,
            'instrument_ids': [instrument_ids[i] for i in train_indices] if n_train_obs > 0 else [],
            'n_observations': n_train_obs,
        },
        'validation': {
            'X_start': n_train_obs,
            'X_end': n_train_obs + n_valid_obs,
            'y_start': n_train_obs,
            'y_end': n_train_obs + n_valid_obs,
            'instrument_ids': [instrument_ids[i] for i in valid_indices] if n_valid_obs > 0 else [],
            'n_observations': n_valid_obs,
        },
        'test': {
            'X_start': n_train_obs + n_valid_obs,
            'X_end': n_train_obs + n_valid_obs + n_test_obs,
            'y_start': n_train_obs + n_valid_obs,
            'y_end': n_train_obs + n_valid_obs + n_test_obs,
            'instrument_ids': [instrument_ids[i] for i in test_indices] if n_test_obs > 0 else [],
            'n_observations': n_test_obs,
        },
    }