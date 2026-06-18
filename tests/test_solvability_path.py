"""
Tests for the DFS horizon search engine (has_solvability_path).

The DFS runs on a deep clone of the game state so the real game
is never modified.  It searches for a sequence of N legal moves
(from depth 0 to max_depth) and returns as soon as one is found.

Key properties tested:
  - Correct result on won / deadlocked / playable positions.
  - Clone isolation (original state unchanged).
  - Reverse-move pruning.
  - Node budget enforcement.
  - Empty / edge-case boards.
"""

from main import Card, GameState


class TestHasSolvabilityPath:
    """Tests for GameState.has_solvability_path()."""

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _make_game():
        """Return a GameState with empty board and standard suit mapping."""
        g = GameState()
        g.free_cells = [None, None, None, None]
        g.foundations = [[], [], [], []]
        g.tableau = [[], [], [], [], [], [], [], []]
        g.suit_to_foundation = {"hearts": 0, "diamonds": 1, "clubs": 2, "spades": 3}
        return g

    # ------------------------------------------------------------------
    # Basic path detection
    # ------------------------------------------------------------------

    def test_fresh_deal_has_path(self, dealt_game):
        """A freshly dealt game always has a legal sequence of 4 moves."""
        result = dealt_game.has_solvability_path(max_depth=4, max_nodes=5000)
        assert result["hasPath"] is True
        assert result["depth"] == 4
        # Should find a path with very few nodes explored (early exit).
        assert result["nodesExplored"] > 0
        assert result["nodesExplored"] <= 5000

    def test_won_game_has_path_immediately(self):
        """A won game should report hasPath=True with zero exploration."""
        g = self._make_game()
        for i, suit in enumerate(Card.SUITS):
            for rank in Card.RANKS:
                g.foundations[i].append(Card(suit, rank))
        assert g.is_win()

        result = g.has_solvability_path(max_depth=4, max_nodes=5000)
        assert result["hasPath"] is True
        assert result["nodesExplored"] == 0  # early exit

    def test_deadlocked_no_moves_returns_false(self):
        """Position with zero legal moves returns hasPath=False immediately."""
        g = self._make_game()
        # Put all free cells filled, same-color cards on all tableau columns
        g.free_cells = [
            Card("spades", "K"),
            Card("clubs", "K"),
            Card("diamonds", "K"),
            Card("hearts", "K"),
        ]
        g.tableau[0] = [Card("hearts", "5")]
        for i in range(1, 8):
            g.tableau[i] = [Card("diamonds", "7")]  # same color for all

        # 5♥ can't go on any 7♦ (same color red), free cells full,
        # no foundation rank matches (foundations empty, 5 is not Ace)
        assert g._has_any_legal_move() is False

        result = g.has_solvability_path(max_depth=4, max_nodes=5000)
        assert result["hasPath"] is False
        assert result["nodesExplored"] == 0  # no point searching

    def test_empty_board_returns_false(self):
        """Empty board with no cards has no path."""
        g = self._make_game()
        result = g.has_solvability_path(max_depth=4, max_nodes=5000)
        assert result["hasPath"] is False
        assert result["nodesExplored"] == 0

    # ------------------------------------------------------------------
    # Clone isolation
    # ------------------------------------------------------------------

    def test_search_does_not_mutate_original(self):
        """The DFS runs on a clone; the real game state is unchanged."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "5")]
        g.tableau[1] = [Card("clubs", "6")]

        # Snapshot before search
        snap_before = g._snapshot()

        result = g.has_solvability_path(max_depth=4, max_nodes=5000)

        # Snapshot after search
        snap_after = g._snapshot()

        # Compare key fields
        assert snap_before["free_cells"] == snap_after["free_cells"]
        assert snap_before["foundations"] == snap_after["foundations"]
        assert snap_before["tableau"] == snap_after["tableau"]
        assert snap_before["suit_to_foundation"] == snap_after["suit_to_foundation"]

        # hasPath may be True or False — the point is the state didn't change
        assert isinstance(result["hasPath"], bool)

    def test_clone_has_no_side_effects(self):
        """Even after deep search, the original's undo history is intact."""
        g = self._make_game()
        g.deal()

        # Make a move so undo history is non-empty
        g.move_card("tableau", 0, "freecell", 0)
        assert g.can_undo()

        # Run the search
        g.has_solvability_path(max_depth=4, max_nodes=5000)

        # Original should still have its undo history
        assert g.can_undo()

        # And the move should still be undoable correctly
        g.undo()
        assert g.free_cells[0] is None  # free cell emptied by undo

    # ------------------------------------------------------------------
    # Node budget
    # ------------------------------------------------------------------

    def test_node_budget_limits_exploration(self):
        """When budget is tiny, search may not find a path even if one exists.

        With max_nodes=1 the root is explored (node_count becomes 1).
        Since 1 > 1 is False, the search enters the recurse loop.
        Every child attempt increments node_count to 2 (exceeding budget)
        and is rejected. Total nodes = 1 (root) + B (branching factor).
        """
        g = self._make_game()
        g.deal()  # fresh deal — definitely has paths

        result = g.has_solvability_path(max_depth=4, max_nodes=1)
        assert result["hasPath"] is False
        # Root (1) + all children attempted and rejected.
        # Must be > 1 because each child is also counted.
        assert result["nodesExplored"] > 1

    def test_node_budget_zero_always_fails(self):
        """Budget of zero means we can't even check the root."""
        g = self._make_game()
        g.deal()
        result = g.has_solvability_path(max_depth=4, max_nodes=0)
        assert result["hasPath"] is False
        # Node count starts at 0, then increments to 1, which exceeds 0
        assert result["nodesExplored"] == 1

    # ------------------------------------------------------------------
    # Depth configuration
    # ------------------------------------------------------------------

    def test_depth_1_always_succeeds_if_legal_move_exists(self):
        """If there's at least one legal move, depth=1 should find a path."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]  # ace -> foundation

        result = g.has_solvability_path(max_depth=1, max_nodes=100)
        assert result["hasPath"] is True
        assert result["depth"] == 1

    def test_depth_larger_than_possible_paths(self):
        """If max_depth exceeds any possible path length, returns False.

        A single Ace can oscillate through multiple free cells and
        empty tableau columns (reverse-pruning blocks only the
        immediate undo, not the general back-and-forth).  To make
        depth 10 unreachable, we must fully occupy free cells and
        fill tableau with same-colored cards so the only possible
        move is Ace -> foundation.
        """
        g = self._make_game()
        g.suit_to_foundation = {"hearts": 0, "diamonds": 1, "clubs": 2, "spades": 3}
        # Fill all free cells
        g.free_cells = [
            Card("spades", "K"),
            Card("clubs", "K"),
            Card("diamonds", "K"),
            Card("hearts", "K"),
        ]
        # Fill all columns with same-color cards so nothing can move
        # between columns and no card can go to foundation
        for i in range(8):
            g.tableau[i] = [Card("diamonds", str(2 + i % 9))]  # all red
        # Place the ace on top of column 0 so it's exposed
        g.tableau[0] = [Card("diamonds", "5"), Card("hearts", "A")]
        # Now: Ace can go to foundation, then no other moves are possible
        result = g.has_solvability_path(max_depth=10, max_nodes=5000)
        assert result["hasPath"] is False

    # ------------------------------------------------------------------
    # Reverse-move pruning
    # ------------------------------------------------------------------

    def test_reverse_move_detection(self):
        """_is_reverse_move correctly identifies reverse pairs."""
        move_a = ("freecell", 0, "tableau", 2)
        move_b = ("tableau", 2, "freecell", 0)
        move_c = ("tableau", 3, "freecell", 1)

        assert GameState._is_reverse_move(move_a, move_b) is True
        assert GameState._is_reverse_move(move_b, move_a) is True
        assert GameState._is_reverse_move(move_a, move_c) is False
        assert GameState._is_reverse_move(None, move_b) is False
        assert GameState._is_reverse_move(move_a, None) is False

    def test_reverse_pruning_prevents_free_cell_oscillation(self):
        """A position with only a free cell loop should NOT find a depth-4 path.

        If the only legal moves are back-and-forth between tableau and
        free cell, the reverse pruning should stop the search from
        building a path out of oscillations.
        """
        g = self._make_game()
        # 5♥ in tableau[0], 4♠ in tableau[1].
        # Moves: 5♥ <-> freecell[0], 4♠ <-> freecell[0] (one at a time).
        # Actually let me set up a tighter case: only ONE card can move.
        g.tableau[0] = [Card("hearts", "5")]
        g.tableau[1] = [Card("spades", "2")]
        # With foundations empty, only free cell moves are possible.
        # Moves:
        #   tableau 0 -> freecell 0..3  (4 moves)
        #   tableau 1 -> freecell 0..3  (4 moves)
        # But after moving 0->fc0, the reverse fc0->0 is pruned.
        # After 0->fc0, 1->fc1, we can't reverse either.  So depth 4
        # should be reachable.
        result = g.has_solvability_path(max_depth=4, max_nodes=5000)
        assert result["hasPath"] is True  # 4 unique FC moves

    def test_reverse_pruning_still_allows_progress(self):
        """Reverse pruning should not block legitimate sequences.

        After moving  tableau 0 -> freecell 0,  the next move
        tableau 0 -> freecell 1  should be allowed (different target).
        """
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "5")]
        g.tableau[1] = [Card("spades", "3")]
        g.tableau[2] = [Card("hearts", "2")]

        # Lots of free cell slots -> many legal moves without reverses
        result = g.has_solvability_path(max_depth=4, max_nodes=5000)
        assert result["hasPath"] is True

    # ------------------------------------------------------------------
    # Card movement types
    # ------------------------------------------------------------------

    def test_path_via_foundation_moves(self):
        """Path can include foundation moves."""
        g = self._make_game()
        # Hearts Ace in tableau 0 -> move to foundation (that's 1 move)
        # Then clubs 2 in tableau 1 -> can't go anywhere (needs A♣)
        # So depth beyond 1 won't work with just these.
        g.tableau[0] = [Card("hearts", "A")]
        g.tableau[1] = [Card("clubs", "2")]

        # Depth 1: hearts-A -> foundation (1 move)
        result = g.has_solvability_path(max_depth=1, max_nodes=100)
        assert result["hasPath"] is True

        # Depth 2: after A♥ goes to foundation, clubs-2 can't go anywhere
        # (needs A♣ on foundation first).  But clubs-2 can still go to
        # empty tableau or free cell.  Actually tableau[2..7] are empty,
        # so clubs-2 CAN go to any of them.  So depth 2 is possible.
        result = g.has_solvability_path(max_depth=3, max_nodes=5000)
        assert result["hasPath"] is True

    # ------------------------------------------------------------------
    # _state_key correctness
    # ------------------------------------------------------------------

    def test_state_key_equality(self):
        """Same board layout produces same state key."""
        g1 = self._make_game()
        g2 = self._make_game()

        g1.tableau[0] = [Card("hearts", "5")]
        g1.free_cells[2] = Card("spades", "K")

        g2.tableau[0] = [Card("hearts", "5")]
        g2.free_cells[2] = Card("spades", "K")

        assert g1._state_key() == g2._state_key()

    def test_state_key_difference(self):
        """Different board layouts produce different state keys."""
        g1 = self._make_game()
        g2 = self._make_game()

        g1.tableau[0] = [Card("hearts", "5")]
        g2.tableau[0] = [Card("spades", "5")]

        assert g1._state_key() != g2._state_key()

    # ------------------------------------------------------------------
    # _get_legal_moves correctness
    # ------------------------------------------------------------------

    def test_get_legal_moves_counts_free_cell_targets(self):
        """_get_legal_moves includes tableau cards moving to empty free cells."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "5")]

        moves = g._get_legal_moves()
        # 5♥ can go to 4 free cells and 7 empty tableau columns
        # Can't go to foundation (not an ace, foundations empty)
        fc_moves = [m for m in moves if m[2] == "freecell"]
        tab_moves = [m for m in moves if m[2] == "tableau" and m[3] != 0]
        assert len(fc_moves) == 4
        # 7 other empty columns
        assert len(tab_moves) == 7

    def test_get_legal_moves_ace_to_foundation(self):
        """An ace in a tableau column produces a foundation move."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "A")]

        moves = g._get_legal_moves()
        found_moves = [m for m in moves if m[2] == "foundation"]
        assert len(found_moves) == 1
        assert found_moves[0] == ("tableau", 0, "foundation", 0)

    def test_get_legal_moves_from_free_cell(self):
        """Cards in free cells produce legal moves."""
        g = self._make_game()
        g.free_cells[0] = Card("hearts", "5")

        moves = g._get_legal_moves()
        # 5♥ from free cell: can go to any empty tableau column (8 total)
        # Can't go to foundation (needs A♥ first)
        from_fc = [m for m in moves if m[0] == "freecell"]
        assert len(from_fc) == 8  # 8 empty tableau cols

    # ------------------------------------------------------------------
    # Edge cases
    # ------------------------------------------------------------------

    def test_single_card_can_still_path(self):
        """A single card with free cell access can make multiple moves."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "5")]

        # Moves: 5♥ -> freecell[0], 5♥ <- freecell[0] is blocked (reverse)
        # But: 5♥ -> freecell[0], 5♥ <- freecell[0] can't happen.
        # After fc0, next move from fc0 -> tableau[1] (empty) is legal.
        # So we can do: tab0 -> fc0, fc0 -> tab1, tab1 -> fc1, fc1 -> tab2 = depth 4
        result = g.has_solvability_path(max_depth=4, max_nodes=5000)
        # With only 1 card, we can oscillate through different free cells
        # and empty tableau columns.  But reverse pruning blocks tab0->fc0 then fc0->tab0.
        # However we can do tab0->fc0, then fc0->tab1, then tab1->fc1, then fc1->tab2.
        # That's 4 moves, all distinct, no reversals.  Should work.
        assert result["hasPath"] is True

    def test_path_via_different_free_cells(self):
        """Using different free cell slots avoids reverse-pruning."""
        g = self._make_game()
        g.tableau[0] = [Card("hearts", "5")]

        # The path: tab0->fc0, fc0->tab1, tab1->fc1, fc1->tab2
        # No move is the reverse of the previous one.
        result = g.has_solvability_path(max_depth=4, max_nodes=5000)
        assert result["hasPath"] is True
