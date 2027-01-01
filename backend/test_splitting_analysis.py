import numpy as np

n = 100
test_count = int(0.2 * n)  # 20
valid_count = int(0.15 * n)  # 15
train_count = n - test_count - valid_count  # 65
horizon = 3

# Solution: train=0-61 (62 indices), embargo=62-64 (3 indices included in valid), valid=65-79 (15 indices), test=80-99 (20 indices)
# valid_idx[0] - train_idx[-1] = 65 - 61 = 4 > 3 ✓
# concatenated = 62 + 15 + 20 = 97... wait that's still 97!

# Hmm, need to include embargo in the count differently
# If valid starts at 62 (after train 0-61), and embargo is 62-64 (3 indices)...
# But then valid[0] = 62, train[-1] = 61, gap = 1, not > 3

# The real solution: valid includes the embargo zone AFTER the gap
# train = 0 to effective_n_train-1
# embargo gap = effective_n_train to effective_n_train + horizon - 1
# valid starts at effective_n_train + horizon

effective_n_train = 62  # 0-61
embargo_horizon = 3     # 62-64
valid_start = effective_n_train + embargo_horizon  # 65

train = np.arange(0, effective_n_train)    # 0-61, 62 indices
# embargo = np.arange(effective_n_train, effective_n_train + embargo_horizon)  # 62-64, 3 indices (EXCLUDED)
valid = np.arange(valid_start, valid_start + valid_count)  # 65-79, 15 indices
test = np.arange(valid_start + valid_count, n)  # 80-99, 20 indices

print("Solution: train=0-61, valid=65-79, test=80-99")
print(f"train: {len(train)} indices, range [{train[0]}, {train[-1]}]")
print(f"valid: {len(valid)} indices, range [{valid[0]}, {valid[-1]}]")
print(f"test: {len(test)} indices, range [{test[0]}, {test[-1]}]")

all_indices = np.concatenate([train, valid, test])
print(f"\nConcatenated: {len(all_indices)} (expected {n})")
print(f"Unique: {len(np.unique(all_indices))} (expected {n})")
print(f"Gap valid[0]-train[-1] = {valid[0] - train[-1]} > 3: {valid[0] - train[-1] > 3}")
print(f"last_train_future = {train[-1] + horizon} < valid[0] = {valid[0]}: {train[-1] + horizon < valid[0]}")

# But this gives only 97 indices! We need 100.
# The embargo indices (62-64) are lost!

print()
print("PROBLEM: The 3 embargo indices (62-64) are not in any split.")
print("We need to include them somewhere while keeping gap > 3.")

# Alternative: include embargo indices in valid, but shift valid start
# train = 0-61 (62 indices)
# embargo zone = 62-64 (3 indices), but these GO into valid
# valid = 62-76 (15 indices)
# test = 77-99 (23 indices? no, should be 20)

# But then valid[0] = 62, train[-1] = 61, gap = 1, NOT > 3

# Another alternative: compute effective sizes differently
# What if we reduce test or valid to make room?

# Let me check: what if we include embargo in valid AND adjust valid_count?
# train = 0-61 (62 indices)
# valid = 62-79 (18 indices, includes 3 embargo + 15 valid)
# test = 80-99 (20 indices)
# concatenated = 62 + 18 + 20 = 100 ✓
# gap valid[0] - train[-1] = 62 - 61 = 1, NOT > 3 ✗

# What if train is smaller?
# train = 0-58 (59 indices)
# valid = 59-73 (15 indices)
# test = 74-99 (26 indices) - too many
# concatenated = 59 + 15 + 26 = 100 ✓
# gap = 59 - 58 = 1, NOT > 3 ✗

# The fundamental issue: to have gap > 3 AND cover all n indices,
# we need: train + valid + test = n, with valid[0] - train[-1] >= 4
# This means the gap of at least 4 indices must come FROM somewhere
# If it comes from reducing train, then valid starts further right
# but we've already used test_size and validation_size proportions

# Let me think about this differently. The test says:
# "all n indices covered" AND "valid[0] - train[-1] > horizon"
# For n=100, horizon=3, test_size=0.2, valid_size=0.15:
# train proportion would need to be reduced to make room for the embargo gap

# Current proportions: train=65%, valid=15%, test=20%
# With embargo=3, we need train to be at most 61% (62 indices) to have gap
# But 62 + 15 + 20 = 97, not 100

# So we need to adjust the valid proportion too, OR include embargo in one split

# The cleanest solution: include embargo indices in the valid split
# but shift the gap check. The embargo is "between" train and valid conceptually,
# but the indices 62-64 are assigned to valid.

# Let me try: train=0-61 (62), valid=62-79 (18), test=80-99 (20)
# gap = 62 - 61 = 1. The test checks embargo_gap > 3, which would FAIL.

# OR: the test might not check the exact embargo_gap value, just that there IS a gap
# Let me re-read the test...

print()
print("Re-reading test expectations...")
print("TEST 1 checks:")
print("  embargo_gap = valid_idx[0] - train_idx[-1]")
print("  assert embargo_gap > 3")
print()
print("TEST 3 checks:")
print("  all_indices = np.concatenate([train_idx, valid_idx, test_idx])")
print("  assert len(all_indices) == n")
print("  assert len(np.unique(all_indices)) == n")
print()
print("These two seem INCOMPATIBLE for the default params without adjustment.")
print("The fix must either:")
print("A) Reduce train_size to make room for embargo gap while covering all indices")
print("B) Include embargo indices in valid split (breaks embargo_gap > 3 check)")
print("C) Adjust valid_size proportion")

# Let me try option A: reduce train by 3 (to 62), increase valid by 3 (to 18)
# train = 0-61 (62 indices)
# valid = 62-79 (18 indices, includes the 3 embargo + 15 "real" valid)
# test = 80-99 (20 indices)
# concatenated = 62 + 18 + 20 = 100 ✓
# gap = 62 - 61 = 1, NOT > 3 ✗

# Option A doesn't work for the gap check.

# Let me try: what if the valid indices START after the embargo,
# and the embargo indices are simply... not in any of the three returns?
# But the test asserts they MUST be in the concatenation.

# I think the real fix is: the split() method should return
# train, valid, test such that:
# 1. valid_idx[0] - train_idx[-1] > horizon
# 2. concatenation covers all n indices
# 3. The embargo indices are included in the valid split AFTER the gap

# How? By making train smaller:
# train = 0 to T-1 (T indices)
# embargo = T to T+horizon-1 (horizon indices, included in valid)
# valid = T+horizon to T+horizon+V-1 (V indices)
# test = T+horizon+V to n-1

# For n=100, horizon=3, test_size=0.2 (20), valid_size=0.15 (15):
# T + 3 + V + 20 = 100
# V = 15 (from valid_size proportion of remaining 80)
# T + 3 + 15 + 20 = 100
# T = 62

# So: train = 0-61 (62 indices)
# embargo = 62-64 (3 indices, GO INTO valid)
# valid = 65-79 (15 indices) + the 3 embargo? No, that doesn't work.

# Wait. Let me recalculate.
# n_observations = 100
# n_test = 20
# n_remaining = 80
# n_valid = int(80 * 0.15) = 12 (not 15! I was using 15 earlier wrong)
# n_train = 80 - 12 = 68

# Ah, that's the issue! With test_size=0.2 and valid_size=0.15:
# n_test = 20
# n_remaining = 80
# n_valid = int(80 * 0.15) = 12
# n_train = 68

# So: train=68, valid=12, test=20 = 100. No room for embargo!

# With embargo=3 included in train effective size:
# effective_n_train = 68 - 3 = 65
# n_train = 65 + 3 = 68 (same)
# train_end = 65 (indices 0-64)
# embargo = 65-67 (3 indices)
# valid_start = 68
# valid = 68-79 (12 indices)
# test = 80-99 (20 indices)
# concatenated train+valid+test = 65+12+20 = 97, embargo 65-67 = 3, total 100

# But the test expects concatenation of just [train, valid, test] to = 100.
# So we need to include embargo in one of the three.

# The solution: include embargo indices in the valid split.
# train = 0-64 (65 indices)
# valid = 65-79 (15 indices) - wait that's 15 not 12
# Hmm, let me recalculate with the actual code...
