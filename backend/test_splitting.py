import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from app.ml.splitting import ChronologicalSplitter
import numpy as np

# Test 1: test_split_basic - expects split() to return Dict with train/valid/test keys
print("=" * 60)
print("Test 1: test_split_basic")
print("=" * 60)
n = 100
splitter = ChronologicalSplitter(test_size=0.2, validation_size=0.15, horizon=3)
try:
    split_result = splitter.split(n)
    print(f"split() returned: {type(split_result)}")
    print(f"Keys: {split_result.keys() if hasattr(split_result, 'keys') else 'N/A'}")
    # Check if it's a Dict
    if isinstance(split_result, dict):
        print("It's a Dict - accessing keys...")
        train_idx = np.arange(split_result['train']['X_start'], split_result['train']['X_end'])
        valid_idx = np.arange(split_result['validation']['X_start'], split_result['validation']['X_end'])
        test_idx = np.arange(split_result['test']['X_start'], split_result['test']['X_end'])

        # Check all indices are used exactly once
        all_indices = np.concatenate([train_idx, valid_idx, test_idx])
        print(f"len(all_indices)={len(all_indices)}, n={n}")
        print(f"len(np.unique(all_indices))={len(np.unique(all_indices))}")

        assert len(all_indices) == n, f"len(all_indices)={len(all_indices)} != {n}"
        assert len(np.unique(all_indices)) == n, f"len(np.unique(all_indices))={len(np.unique(all_indices))} != {n}"

        # Check order: train < valid < test
        print(f"train_idx[-1]={train_idx[-1]}, valid_idx[0]={valid_idx[0]}, test_idx[0]={test_idx[0]}")
        assert train_idx[-1] < valid_idx[0], f"train_idx[-1]={train_idx[-1]} not < valid_idx[0]={valid_idx[0]}"
        assert valid_idx[-1] < test_idx[0], f"valid_idx[-1]={valid_idx[-1]} not < test_idx[0]={test_idx[0]}"

        # Check embargo between train and valid
        embargo_gap = valid_idx[0] - train_idx[-1]
        print(f"embargo_gap={embargo_gap}, horizon=3")
        assert embargo_gap > 3, f"embargo_gap={embargo_gap} not > 3"

        print("TEST 1 PASSED!")
    else:
        print(f"split() returned {type(split_result)}, expected Dict. Trying to use as Tuple...")
        # Maybe it returned Tuple
        if isinstance(split_result, tuple) and len(split_result) == 3:
            train_idx, valid_idx, test_idx = split_result
            all_indices = np.concatenate([train_idx, valid_idx, test_idx])
            print(f"len(all_indices)={len(all_indices)}, n={n}")
            assert len(all_indices) == n
            assert len(np.unique(all_indices)) == n
            print("TEST 1 PASSED (Tuple form)!")
        else:
            print(f"FAILED: split() returned {type(split_result)}, expected Dict or Tuple of 3 arrays")
except Exception as e:
    print(f"TEST 1 FAILED: {e}")

# Test 2: test_split_with_embargo
print("\n" + "=" * 60)
print("Test 2: test_split_with_embargo")
print("=" * 60)
n = 50
horizon = 5
splitter = ChronologicalSplitter(test_size=0.2, validation_size=0.15, horizon=horizon)
try:
    split_result = splitter.split(n)
    if isinstance(split_result, dict):
        train_idx = np.arange(split_result['train']['X_start'], split_result['train']['X_end'])
        valid_idx = np.arange(split_result['validation']['X_start'], split_result['validation']['X_end'])
        test_idx = np.arange(split_result['test']['X_start'], split_result['test']['X_end'])

        # No train index should be within horizon of valid start
        violations = 0
        for i in train_idx:
            for j in valid_idx:
                if j - i <= horizon and j > i:
                    violations += 1
        print(f"Violations: {violations}")
        if violations == 0:
            print("TEST 2 PASSED!")
        else:
            print(f"TEST 2 FAILED: {violations} violations of embargo")
    else:
        print(f"split() returned {type(split_result)}, expected Dict")
except Exception as e:
    print(f"TEST 2 FAILED: {e}")

# Test 3: test that split() returns Tuple[np.ndarray, np.ndarray, np.ndarray]
print("\n" + "=" * 60)
print("Test 3: split() should return Tuple of arrays")
print("=" * 60)
n = 100
splitter = ChronologicalSplitter(test_size=0.2, validation_size=0.15, horizon=3)
try:
    result = splitter.split(n)
    print(f"Result type: {type(result)}")
    if isinstance(result, tuple) and len(result) == 3:
        train_idx, valid_idx, test_idx = result
        print(f"train_idx shape: {train_idx.shape}, valid_idx shape: {valid_idx.shape}, test_idx shape: {test_idx.shape}")
        print(f"train_idx dtype: {train_idx.dtype}, valid_idx dtype: {valid_idx.dtype}, test_idx dtype: {test_idx.dtype}")
        all_indices = np.concatenate([train_idx, valid_idx, test_idx])
        print(f"len(all_indices)={len(all_indices)}, n={n}")
        assert len(all_indices) == n
        assert len(np.unique(all_indices)) == n
        print("TEST 3 PASSED!")
    else:
        print(f"FAILED: Expected Tuple of 3 arrays, got {type(result)}")
except Exception as e:
    print(f"TEST 3 FAILED: {e}")
