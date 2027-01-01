import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from app.ml.splitting import ChronologicalSplitter
import numpy as np

print("=" * 60)
print("Detailed analysis of ChronologicalSplitter.split()")
print("=" * 60)

# Test with n=100, horizon=3, test_size=0.2, validation_size=0.15
n = 100
splitter = ChronologicalSplitter(test_size=0.2, validation_size=0.15, horizon=3)

# Call split() - it returns a Tuple
result = splitter.split(n)
print(f"\nsplit() returns: {type(result)}")
if isinstance(result, tuple):
    train_idx, valid_idx, test_idx = result
    print(f"train_idx: {len(train_idx)} indices, range [{train_idx[0]}, {train_idx[-1]}]")
    print(f"valid_idx: {len(valid_idx)} indices, range [{valid_idx[0]}, {valid_idx[-1]}]")
    print(f"test_idx: {len(test_idx)} indices, range [{test_idx[0]}, {test_idx[-1]}]")

    all_indices = np.concatenate([train_idx, valid_idx, test_idx])
    print(f"\nConcatenated length: {len(all_indices)} (expected {n})")
    print(f"Unique count: {len(np.unique(all_indices))} (expected {n})")
    print(f"Sum matches: {len(all_indices) == n}")
    print(f"Unique matches: {len(np.unique(all_indices)) == n}")

    print(f"\ntrain_idx[-1] = {train_idx[-1]}")
    print(f"valid_idx[0] = {valid_idx[0]}")
    print(f"Gap: valid_idx[0] - train_idx[-1] = {valid_idx[0] - train_idx[-1]}")
    print(f"Gap > horizon (3): {valid_idx[0] - train_idx[-1] > 3}")

    print(f"\ntrain_idx[-1] + horizon = {train_idx[-1] + 3}")
    print(f"valid_idx[0] = {valid_idx[0]}")
    print(f"last_train_future < first_valid: {train_idx[-1] + 3 < valid_idx[0]}")

print("\n" + "=" * 60)
print("Now trying with embargo included in train")
print("=" * 60)

# Try including embargo in train
effective_n_train = max(1, 68 - 3)  # n_train - embargo
train_with_embargo = np.arange(0, effective_n_train + 3)  # include embargo
valid_no_embargo = np.arange(effective_n_train + 3, effective_n_train + 3 + 12)
test = np.arange(effective_n_train + 3 + 12, n)

print(f"train_with_embargo: {len(train_with_embargo)} indices, range [{train_with_embargo[0]}, {train_with_embargo[-1]}]")
print(f"valid_no_embargo: {len(valid_no_embargo)} indices, range [{valid_no_embargo[0]}, {valid_no_embargo[-1]}]")
print(f"test: {len(test)} indices, range [{test[0]}, {test[-1]}]")

all_idx = np.concatenate([train_with_embargo, valid_no_embargo, test])
print(f"\nConcatenated length: {len(all_idx)} (expected {n})")
print(f"Unique count: {len(np.unique(all_idx))} (expected {n})")

print(f"\nvalid_idx[0] - train_idx[-1] = {valid_no_embargo[0] - train_with_embargo[-1]}")
print(f"Gap > 3: {valid_no_embargo[0] - train_with_embargo[-1] > 3}")

print("\n" + "=" * 60)
print("Trying: embargo at start of valid")
print("=" * 60)

# Try including embargo at start of valid
train_no_embargo = np.arange(0, effective_n_train)  # 0 to 64
valid_with_embargo = np.arange(effective_n_train - 3, effective_n_train - 3 + 12 + 3)  # start 3 before
# Actually let me just compute properly

train_no_embargo = np.arange(0, effective_n_train)  # 0-64, 65 indices
# valid starts right after train, but includes embargo at start
valid_start_idx = effective_n_train  # 65
valid_with_embargo = np.arange(valid_start_idx, valid_start_idx + 12 + 3)  # 65-79, 15 indices
test = np.arange(valid_start_idx + 12 + 3, n)  # 80-99, 20 indices

print(f"train_no_embargo: {len(train_no_embargo)} indices, range [{train_no_embargo[0]}, {train_no_embargo[-1]}]")
print(f"valid_with_embargo: {len(valid_with_embargo)} indices, range [{valid_with_embargo[0]}, {valid_with_embargo[-1]}]")
print(f"test: {len(test)} indices, range [{test[0]}, {test[-1]}]")

all_idx = np.concatenate([train_no_embargo, valid_with_embargo, test])
print(f"\nConcatenated length: {len(all_idx)} (expected {n})")
print(f"Unique count: {len(np.unique(all_idx))} (expected {n})")

print(f"\nvalid_with_embargo[0] - train_no_embargo[-1] = {valid_with_embargo[0] - train_no_embargo[-1]}")
print(f"Gap > 3: {valid_with_embargo[0] - train_no_embargo[-1] > 3}")
