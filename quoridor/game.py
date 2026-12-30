"""Quoridor rules: board, pawn moves (with jumps), walls and wall legality.

Board coordinates:
Squares are numbered row by row: cell = r * N + c, with r = 0 at the TOP of
the board and c = 0 on the LEFT.

Player 0 (shown as "Player 1", blue) starts in the middle of the bottom row
and must reach the top row (r = 0). Player 1 (shown as "Player 2", red) starts
in the middle of the top row and must reach the bottom row (r = N - 1).
Player 0 moves first.

Walls:
A wall is two squares long and sits on one of the (N-1) x (N-1) points where
four squares meet. The point at row r, column c (0 <= r, c <= N-2) is the
corner shared by squares (r, c), (r, c+1), (r+1, c) and (r+1, c+1).

* A horizontal wall ('H') at that point blocks moving between rows r and r+1
  in columns c and c+1.
* A vertical wall ('V') at that point blocks moving between columns c and c+1
  in rows r and r+1.

Moves are small tuples:  ('P', cell)  for a pawn move,  ('H', anchor) or
('V', anchor) for a wall, where anchor = r * (N - 1) + c.

Speed matters because the search calls this code millions of times, so each
square keeps a 4-bit mask of the directions that are still open, and moves are
applied and undone in place instead of copying the whole state.
"""

from collections import deque

# Direction bits for the "open" mask of each square.
NORTH, SOUTH, WEST, EAST = 1, 2, 4, 8
DIRECTIONS = (NORTH, SOUTH, WEST, EAST)
OPPOSITE = {NORTH: SOUTH, SOUTH: NORTH, WEST: EAST, EAST: WEST}
# Directions that are at a right angle to each direction (used for side jumps).
PERPENDICULAR = {NORTH: (WEST, EAST), SOUTH: (WEST, EAST),
                 WEST: (NORTH, SOUTH), EAST: (NORTH, SOUTH)}

# Walls each player gets on each board size. 10 is the official number for 9x9.
DEFAULT_WALLS = {5: 4, 7: 7, 9: 10}

PLAYER_NAMES = ("Player 1", "Player 2")


class Quoridor:
    """A Quoridor position that can apply and undo moves in place."""

    def __init__(self, size=9, walls_per_player=None):
        if size not in (5, 7, 9):
            raise ValueError("Board size must be 5, 7 or 9")
        self.N = size
        n = size
        self.walls_per_player = (walls_per_player if walls_per_player is not None
                                 else DEFAULT_WALLS[size])
        # Moving one step in each direction changes the cell index by this much.
        self.delta = {NORTH: -n, SOUTH: n, WEST: -1, EAST: 1}
        # Open-direction mask: the board edge counts as a wall.
        self.open = []
        for r in range(n):
            for c in range(n):
                mask = 0
                if r > 0:
                    mask |= NORTH
                if r < n - 1:
                    mask |= SOUTH
                if c > 0:
                    mask |= WEST
                if c < n - 1:
                    mask |= EAST
                self.open.append(mask)
        self.pos = [(n - 1) * n + n // 2, n // 2]       # player 0 bottom, player 1 top
        self.walls_left = [self.walls_per_player, self.walls_per_player]
        self.hwalls = set()     # anchors of horizontal walls
        self.vwalls = set()     # anchors of vertical walls
        self.wall_owner = {}    # (kind, anchor) -> player who placed it (for drawing)
        self.turn = 0
        self.ply = 0
        self._history = []      # undo information

    # basics
    def clone(self):
        """Independent copy (used before handing a position to a search thread)."""
        other = Quoridor.__new__(Quoridor)
        other.N = self.N
        other.walls_per_player = self.walls_per_player
        other.delta = self.delta
        other.open = list(self.open)
        other.pos = list(self.pos)
        other.walls_left = list(self.walls_left)
        other.hwalls = set(self.hwalls)
        other.vwalls = set(self.vwalls)
        other.wall_owner = dict(self.wall_owner)
        other.turn = self.turn
        other.ply = self.ply
        other._history = list(self._history)
        return other

    def goal_row(self, player):
        return 0 if player == 0 else self.N - 1

    def is_goal(self, player, cell):
        return cell // self.N == self.goal_row(player)

    def winner(self):
        """Index of the player who reached their goal row, or None."""
        if self.pos[0] // self.N == 0:
            return 0
        if self.pos[1] // self.N == self.N - 1:
            return 1
        return None

    def is_over(self):
        return self.winner() is not None

    def rc(self, cell):
        return divmod(cell, self.N)

    def anchor_rc(self, anchor):
        return divmod(anchor, self.N - 1)

    # pawn moves
    def pawn_moves(self, player=None):
        """Squares the pawn of `player` (default: side to move) can step to.

        Normal step: one square up, down, left or right (no diagonals).
        Jump: if the other pawn is right next to us, we jump straight over it.
        If a wall or the board edge is behind that pawn, we may instead step to
        the square on its left or right side (the only diagonal step).
        """
        if player is None:
            player = self.turn
        me = self.pos[player]
        other = self.pos[1 - player]
        open_ = self.open
        delta = self.delta
        result = []
        for d in DIRECTIONS:
            if not open_[me] & d:
                continue
            nxt = me + delta[d]
            if nxt != other:
                result.append(nxt)
                continue
            # The other pawn is in the way: try to jump over it.
            if open_[other] & d:
                result.append(other + delta[d])
            else:
                for side in PERPENDICULAR[d]:
                    if open_[other] & side:
                        sq = other + delta[side]
                        if sq != me:
                            result.append(sq)
        return result

    # walls
    def wall_edges(self, kind, anchor):
        """The two square-to-square steps a wall blocks, as (cell, direction)."""
        r, c = divmod(anchor, self.N - 1)
        top_left = r * self.N + c
        if kind == 'H':
            return ((top_left, SOUTH), (top_left + 1, SOUTH))
        return ((top_left, EAST), (top_left + self.N, EAST))

    def wall_conflict(self, kind, anchor):
        """Reason string if the wall overlaps or crosses an existing one, else None."""
        m = self.N - 1
        r, c = divmod(anchor, m)
        if kind == 'H':
            if anchor in self.hwalls:
                return "a wall is already there"
            if (c > 0 and anchor - 1 in self.hwalls) or (c < m - 1 and anchor + 1 in self.hwalls):
                return "it overlaps another wall"
            if anchor in self.vwalls:
                return "it crosses another wall"
        else:
            if anchor in self.vwalls:
                return "a wall is already there"
            if (r > 0 and anchor - m in self.vwalls) or (r < m - 1 and anchor + m in self.vwalls):
                return "it overlaps another wall"
            if anchor in self.hwalls:
                return "it crosses another wall"
        return None

    def _block(self, kind, anchor):
        open_ = self.open
        delta = self.delta
        for cell, d in self.wall_edges(kind, anchor):
            open_[cell] &= ~d
            open_[cell + delta[d]] &= ~OPPOSITE[d]
        (self.hwalls if kind == 'H' else self.vwalls).add(anchor)

    def _unblock(self, kind, anchor):
        open_ = self.open
        delta = self.delta
        for cell, d in self.wall_edges(kind, anchor):
            open_[cell] |= d
            open_[cell + delta[d]] |= OPPOSITE[d]
        (self.hwalls if kind == 'H' else self.vwalls).discard(anchor)

    def wall_problem(self, kind, anchor, player=None):
        """Why 'player' may not place this wall now, or None if it is legal.

        Used by the interface to explain a red wall preview.
        """
        if player is None:
            player = self.turn
        m = self.N - 1
        if not (0 <= anchor < m * m):
            return "it is off the board"
        if self.walls_left[player] <= 0:
            return "no walls left"
        conflict = self.wall_conflict(kind, anchor)
        if conflict:
            return conflict
        self._block(kind, anchor)
        try:
            for p in (0, 1):
                if self.distance_to_goal(p) < 0:
                    return f"it would leave {PLAYER_NAMES[p]} with no path to the goal"
        finally:
            self._unblock(kind, anchor)
        return None

    # BFS
    def distance_to_goal(self, player):
        """Length of the shortest path (BFS) from the player's pawn to its goal row.

        Pawns are ignored, as in the usual Quoridor path rule. Returns -1 if the
        goal cannot be reached.
        """
        n = self.N
        start = self.pos[player]
        goal = 0 if player == 0 else n - 1
        if start // n == goal:
            return 0
        open_ = self.open
        dn, ds = -n, n
        seen = bytearray(n * n)
        seen[start] = 1
        frontier = [start]
        dist = 0
        while frontier:
            dist += 1
            nxt = []
            for u in frontier:
                m = open_[u]
                if m & NORTH:
                    v = u + dn
                    if not seen[v]:
                        if v // n == goal:
                            return dist
                        seen[v] = 1
                        nxt.append(v)
                if m & SOUTH:
                    v = u + ds
                    if not seen[v]:
                        if v // n == goal:
                            return dist
                        seen[v] = 1
                        nxt.append(v)
                if m & WEST:
                    v = u - 1
                    if not seen[v]:
                        seen[v] = 1
                        nxt.append(v)
                if m & EAST:
                    v = u + 1
                    if not seen[v]:
                        seen[v] = 1
                        nxt.append(v)
            frontier = nxt
        return -1

    def shortest_path(self, player):
        """One shortest path (list of cells, pawn first) to the goal row, or None."""
        n = self.N
        start = self.pos[player]
        goal = self.goal_row(player)
        if start // n == goal:
            return [start]
        parent = {start: None}
        queue = deque([start])
        open_ = self.open
        delta = self.delta
        while queue:
            u = queue.popleft()
            m = open_[u]
            for d in DIRECTIONS:
                if m & d:
                    v = u + delta[d]
                    if v not in parent:
                        parent[v] = u
                        if v // n == goal:
                            path = [v]
                            while parent[path[-1]] is not None:
                                path.append(parent[path[-1]])
                            path.reverse()
                            return path
                        queue.append(v)
        return None

    def distance_map(self, player):
        """BFS distance from every square to the player's goal row (-1 = unreachable)."""
        n = self.N
        goal = self.goal_row(player)
        dist = [-1] * (n * n)
        queue = deque()
        for c in range(n):
            cell = goal * n + c
            dist[cell] = 0
            queue.append(cell)
        open_ = self.open
        delta = self.delta
        while queue:
            u = queue.popleft()
            m = open_[u]
            for d in DIRECTIONS:
                if m & d:
                    v = u + delta[d]
                    if dist[v] < 0:
                        dist[v] = dist[u] + 1
                        queue.append(v)
        return dist

    def path_edges(self, path):
        """Set of (cell, direction) steps used by a path, stored both ways round."""
        edges = set()
        if not path:
            return edges
        n = self.N
        for a, b in zip(path, path[1:]):
            diff = b - a
            if diff == -n:
                d = NORTH
            elif diff == n:
                d = SOUTH
            elif diff == -1:
                d = WEST
            else:
                d = EAST
            edges.add((a, d))
            edges.add((b, OPPOSITE[d]))
        return edges

    # move lists
    def legal_walls(self, player=None, paths=None):
        """All legal wall placements for 'player' (default: side to move).

        A wall must not overlap or cross another wall and must leave both
        players a path. Running BFS for all 128 slots is slow, so we use a
        shortcut: if the wall does not block a step of a player's current
        shortest path, that path still exists and no BFS is needed.
        """
        if player is None:
            player = self.turn
        if self.walls_left[player] <= 0:
            return []
        if paths is None:
            paths = (self.shortest_path(0), self.shortest_path(1))
        edges0 = self.path_edges(paths[0])
        edges1 = self.path_edges(paths[1])
        m = self.N - 1
        hwalls, vwalls = self.hwalls, self.vwalls
        result = []
        for kind in ('H', 'V'):
            for anchor in range(m * m):
                c = anchor % m
                r = anchor // m
                if kind == 'H':
                    if (anchor in hwalls or anchor in vwalls
                            or (c > 0 and anchor - 1 in hwalls)
                            or (c < m - 1 and anchor + 1 in hwalls)):
                        continue
                else:
                    if (anchor in vwalls or anchor in hwalls
                            or (r > 0 and anchor - m in vwalls)
                            or (r < m - 1 and anchor + m in vwalls)):
                        continue
                e1, e2 = self.wall_edges(kind, anchor)
                hits0 = e1 in edges0 or e2 in edges0
                hits1 = e1 in edges1 or e2 in edges1
                if hits0 or hits1:
                    self._block(kind, anchor)
                    ok = ((not hits0 or self.distance_to_goal(0) >= 0)
                          and (not hits1 or self.distance_to_goal(1) >= 0))
                    self._unblock(kind, anchor)
                    if not ok:
                        continue
                result.append((kind, anchor))
        return result

    def legal_moves(self):
        """Pawn moves first, then horizontal walls, then vertical walls."""
        if self.is_over():
            return []
        moves = [('P', cell) for cell in self.pawn_moves()]
        moves.extend(self.legal_walls())
        return moves

    def is_legal(self, move):
        kind, x = move
        if self.is_over():
            return False
        if kind == 'P':
            return x in self.pawn_moves()
        return self.wall_problem(kind, x) is None

    # make / undo
    def apply(self, move):
        """Play a move (assumed legal) for the side to move."""
        kind, x = move
        player = self.turn
        if kind == 'P':
            self._history.append((move, self.pos[player]))
            self.pos[player] = x
        else:
            self._history.append((move, None))
            self._block(kind, x)
            self.walls_left[player] -= 1
            self.wall_owner[(kind, x)] = player
        self.turn = 1 - player
        self.ply += 1

    def undo(self):
        move, previous = self._history.pop()
        self.turn = 1 - self.turn
        self.ply -= 1
        kind, x = move
        if kind == 'P':
            self.pos[self.turn] = previous
        else:
            self._unblock(kind, x)
            self.walls_left[self.turn] += 1
            self.wall_owner.pop((kind, x), None)

    @property
    def last_move(self):
        return self._history[-1][0] if self._history else None

    def move_history(self):
        return [m for m, _ in self._history]

    # notation
    def cell_name(self, cell):
        """Like chess: column letter + row number, row 1 at the bottom."""
        r, c = divmod(cell, self.N)
        return f"{chr(ord('a') + c)}{self.N - r}"

    def move_name(self, move):
        """Pawn move: target square ('e2'). Wall: lower-left square of the
        2x2 block the wall sits in, plus 'h' or 'v' ('d4h')."""
        if move is None:
            return "-"
        kind, x = move
        if kind == 'P':
            return self.cell_name(x)
        r, c = divmod(x, self.N - 1)
        return self.cell_name((r + 1) * self.N + c) + kind.lower()

    def parse_move(self, text):
        text = text.strip().lower()
        n = self.N
        if text.endswith(('h', 'v')) and len(text) >= 3:
            c = ord(text[0]) - ord('a')
            r = n - int(text[1:-1]) - 1          # row of the 2x2 block's top squares
            return (text[-1].upper(), r * (n - 1) + c)
        c = ord(text[0]) - ord('a')
        r = n - int(text[1:])
        return ('P', r * n + c)

    # save / load
    def to_dict(self):
        return {
            "size": self.N,
            "walls_per_player": self.walls_per_player,
            "pos": list(self.pos),
            "walls_left": list(self.walls_left),
            "hwalls": sorted(self.hwalls),
            "vwalls": sorted(self.vwalls),
            "wall_owner": [[k, a, p] for (k, a), p in sorted(self.wall_owner.items())],
            "turn": self.turn,
            "ply": self.ply,
        }

    @classmethod
    def from_dict(cls, data):
        game = cls(data["size"], data.get("walls_per_player"))
        for a in data["hwalls"]:
            game._block('H', a)
        for a in data["vwalls"]:
            game._block('V', a)
        game.pos = list(data["pos"])
        game.walls_left = list(data["walls_left"])
        game.turn = data["turn"]
        game.ply = data.get("ply", 0)
        game.wall_owner = {(k, a): p for k, a, p in data.get("wall_owner", [])}
        return game

    def key(self):
        """Hashable summary of the position (used to detect repeated positions)."""
        return (tuple(self.pos), tuple(self.walls_left), frozenset(self.hwalls),
                frozenset(self.vwalls), self.turn)

    def __repr__(self):
        return self.to_text()

    def to_text(self):
        """ASCII drawing, handy for debugging and tests."""
        n = self.N
        lines = []
        for r in range(n):
            row = []
            for c in range(n):
                cell = r * n + c
                ch = '1' if self.pos[0] == cell else '2' if self.pos[1] == cell else '.'
                row.append(ch)
                if c < n - 1:
                    row.append(' ' if self.open[cell] & EAST else '|')
            lines.append(f"{n - r:>2} " + ''.join(row))
            if r < n - 1:
                under = []
                for c in range(n):
                    cell = r * n + c
                    under.append(' ' if self.open[cell] & SOUTH else '-')
                    if c < n - 1:
                        under.append(' ')
                lines.append("   " + ''.join(under))
        lines.append("   " + ' '.join(chr(ord('a') + c) for c in range(n)))
        return '\n'.join(lines)
