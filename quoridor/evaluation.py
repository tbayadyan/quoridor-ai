"""The evaluation function shared by all three agents.

score = (opponent's shortest path - my shortest path)
        + w * (my walls left - opponent's walls left)

The first part says who is closer to winning the race. The second part
rewards keeping walls; w says how much one wall is worth compared to one
step. A finished game scores +WIN or -WIN instead (see agents.py).
"""

DEFAULT_W = 0.5
WIN = 1000


def evaluate(game, player, w=DEFAULT_W):
    """Heuristic value of a (non-finished) position from `player`'s view."""
    my_path = game.distance_to_goal(player)
    opp_path = game.distance_to_goal(1 - player)
    return (opp_path - my_path) + w * (game.walls_left[player] - game.walls_left[1 - player])


def explain(game, player, w=DEFAULT_W):
    """Same as evaluate(), plus a short text that shows the arithmetic."""
    my_path = game.distance_to_goal(player)
    opp_path = game.distance_to_goal(1 - player)
    mine, theirs = game.walls_left[player], game.walls_left[1 - player]
    value = (opp_path - my_path) + w * (mine - theirs)
    text = (f"(opp path {opp_path} - my path {my_path}) + {w:g} x "
            f"(my walls {mine} - opp walls {theirs}) = {value:g}")
    return value, text


def terminal_value(winner, player, ply):
    """Score of a finished game. Quicker wins (and slower losses) score better."""
    return WIN - ply if winner == player else -WIN + ply


def format_value(value):
    if value >= WIN - 200:
        return f"win in {WIN - value:g}"
    if value <= -WIN + 200:
        return f"loss in {value + WIN:g}"
    return f"{value:+g}"
