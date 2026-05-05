"""Simple test to check GameState initialization."""
from main import GameState

g = GameState()
print(f"tableau has {len(g.tableau)} columns")
for i, col in enumerate(g.tableau):
    print(f"  Column {i}: {len(col)} cards")

# Try dealing
try:
    g.deal()
    print(f"\nAfter deal:")
    print(f"tableau has {len(g.tableau)} columns")
    total = sum(len(col) for col in g.tableau)
    print(f"Total cards: {total}")
except Exception as e:
    print(f"Error: {e}")
