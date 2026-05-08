"""Test tableau initialization."""

# Simulate the type annotation and assignment
tableau = [
    [],
    [],
    [],  # 3 columns
    [],
    [],
    [],
    [],
    [],  # 5 columns (total 8)
]

print(f"tableau has {len(tableau)} columns")
for i, col in enumerate(tableau):
    print(f"  Column {i}: {len(col)} cards")
