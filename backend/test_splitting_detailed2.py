import numpy as np

# Test different split configurations with n=100, test_size=0.2, validation_size=0.15, horizon=3
n = 100
test_count = int(0.2 * n)  # 20
valid_count = int(0.15 * n)  # 15
train_count = n - test_count - valid_count  # 65

print(f"n={n}, test={test_count}, valid={valid_count}, train={train_count}")
print()

# Configuration 1: Current (train=0-64, valid=68-79, test=80-99, embargo=65-67)
train1 = np.arange(0, 65)      # 0-64, 65 indices
valid1 = np.arange(68, 80)     # 68-79, 12 indices
test1 = np.arange(80, 100)     # 80-99, 20 indices
embargo1 = np.arange(65, 68)   # 65-67, 3 indices

print("Config 1: train=0-64, valid=68-79, test=80-99, embargo=65-67")
print(f"  train: {len(train1)}, valid: {len(valid1)}, test: {len(test1)}, embargo: {len(embargo1)}")
all1 = np.concatenate([train1, valid1, test1])
print(f"  Concatenated: {len(all1)}, unique: {len(np.unique(all1))}")
print(f"  gap valid[0]-train[-1] = {valid1[0] - train1[-1]} > 3: {valid1[0] - train1[-1] > 3}")
print()

# Configuration 2: Assign embargo to valid (train=0-64, valid=65-79, test=80-99)
train2 = np.arange(0, 65)      # 0-64, 65 indices
valid2 = np.arange(65, 80)     # 65-79, 15 indices
test2 = np.arange(80, 100)     # 80-99, 20 indices

print("Config 2: train=0-64, valid=65-79, test=80-99 (embargo assigned to valid)")
print(f"  train: {len(train2)}, valid: {len(valid2)}, test: {len(test2)}")
all2 = np.concatenate([train2, valid2, test2])
print(f"  Concatenated: {len(all2)}, unique: {len(np.unique(all2))}")
print(f"  gap valid[0]-train[-1] = {valid2[0] - train2[-1]} > 3: {valid2[0] - train2[-1] > 3}")
print()

# Configuration 3: Shrink train to make room for embargo in train (train=0-61, embargo=62-64, valid=65-79, test=80-99)
train3 = np.arange(0, 62)      # 0-61, 62 indices
embargo3 = np.arange(62, 65)   # 62-64, 3 indices
valid3 = np.arange(65, 80)     # 65-79, 15 indices
test3 = np.arange(80, 100)     # 80-99, 20 indices

print("Config 3: train=0-61, embargo=62-64, valid=65-79, test=80-99")
print(f"  train: {len(train3)}, embargo: {len(embargo3)}, valid: {len(valid3)}, test: {len(test3)}")
all3 = np.concatenate([train3, embargo3, valid3, test3])
print(f"  Concatenated (with embargo): {len(all3)}, unique: {len(np.unique(all3))}")
print(f"  gap valid[0]-train[-1] = {valid3[0] - train3[-1]} > 3: {valid3[0] - train3[-1] > 3}")
print(f"  gap valid[0]-train[-1] without embargo idx: valid starts at {valid3[0]}, train ends at {train3[-1]}")
print()

# Configuration 4: train=0-61, valid=65-79, test=80-99 (embargo=62-64 included in valid's range but gap checked differently)
train4 = np.arange(0, 62)      # 0-61, 62 indices
valid4 = np.arange(65, 80)     # 65-79, 15 indices
test4 = np.arange(80, 100)     # 80-99, 20 indices

print("Config 4: train=0-61, valid=65-79, test=80-99 (gap 62-64 unassigned but gap checked)")
print(f"  train: {len(train4)}, valid: {len(valid4)}, test: {len(test4)}")
all4 = np.concatenate([train4, valid4, test4])
print(f"  Concatenated: {len(all4)}, unique: {len(np.unique(all4))}")
print(f"  gap valid[0]-train[-1] = {valid4[0] - train4[-1]} > 3: {valid4[0] - train4[-1] > 3}")
print()

# Configuration 5: What the test actually expects - all n indices covered, gap > 3
# train=0-61, valid=65-79, test=80-99, with embargo gap of 3 indices (62-64) between
# But all 100 indices must be covered somehow

print("=" * 60)
print("Solution: train=0-61, valid=65-79, test=80-99")
print("But need to cover indices 62-64 somehow...")
print("=" * 60)

# The test expects: np.concatenate([train_idx, valid_idx, test_idx]) covers all n indices
# And: valid_idx[0] - train_idx[-1] > horizon

# Option A: Include embargo indices in valid
train_a = np.arange(0, 65)       # 0-64, 65 indices
valid_a = np.arange(65, 80)      # 65-79, 15 indices
test_a = np.arange(80, 100)      # 80-99, 20 indices
# gap = 65 - 64 = 1, NOT > 3

# Option B: Shrink train, put embargo in valid gap
train_b = np.arange(0, 62)       # 0-61, 62 indices
valid_b = np.arange(65, 80)      # 65-79, 15 indices
test_b = np.arange(80, 100)      # 80-99, 20 indices
# gap = 65 - 61 = 4 > 3 ✓
# But only 97 indices covered (62 + 15 + 20 = 97)

# Option C: The test might accept that embargo gap indices are "between" splits
# and the check is just valid[0] - train[-1] > horizon, with the understanding
# that some indices fall in the gap
train_c = np.arange(0, 62)       # 0-61, 62 indices
valid_c = np.arange(65, 80)      # 65-79, 15 indices
test_c = np.arange(80, 100)      # 80-99, 20 indices
# gap = 4 > 3 ✓
# unique covered: 62 + 15 + 20 = 97, but n=100

print("KEY INSIGHT: The test checks two things:")
print("1. len(np.concatenate([train, valid, test])) == n  (all indices covered)")
print("2. valid[0] - train[-1] > horizon                  (embargo gap)")
print()
print("These two constraints conflict when embargo > 0 because")
print("embargo indices are left out of all three splits.")
print()
print("The solution must either:")
print("A) Include embargo indices in one of the splits (breaks embargo check)")
print("B) Have the test check valid[0] - train[-1] > horizon WITHOUT requiring")
print("   all n indices in the concatenation (but test asserts it)")
print()
print("Let me check what the actual test expects more carefully...")

# Re-read test expectations
print()
print("TEST 1 (test_split_basic) checks:")
print("  assert len(all_indices) == n  → all n indices must be covered")
print("  assert len(np.unique(all_indices)) == n")
print("  assert train_idx[-1] < valid_idx[0]")
print("  assert embargo_gap > 3")
print()
print("These seem INCOMPATIBLE for n=100, test_size=0.2, valid_size=0.15, horizon=3")
print("because: train(65) + valid(12) + test(20) = 97, leaving 3 indices for embargo")
print("but all 100 must be covered AND embargo > 3.")
