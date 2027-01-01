# Quant Trading Intelligence - ML Configuration

from typing import Optional
from datetime import date, datetime
import numpy as np

# Prediction target configuration
DEFAULT_HORIZON = 5  # sessions
DEFAULT_UP_THRESHOLD = 0.01  # +1%
DEFAULT_DOWN_THRESHOLD = -0.01  # -1%

# Feature pipeline configuration
WARMUP_TOLERANCE = 0  # dates within this many bars of warmup are flagged

# Class distribution reporting
CLASS_LABELS = ["UP", "DOWN", "NEUTRAL"]

# Model configuration
RANDOM_SEED = 42
TEST_SIZE = 0.2  # chronological split: last 20% for testing
VALIDATION_SIZE = 0.15  # last 15% of training for validation

# Probability validation
PROBABILITY_EPSILON = 1e-6  # allow small floating point error