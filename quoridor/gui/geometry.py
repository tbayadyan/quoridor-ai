"""Pixel geometry of the board (no Tkinter here, so it can be unit-tested).

The board is drawn as N x N squares separated by grooves. Walls are drawn in
the grooves. A click on a square means "move the pawn there"; a click in a
groove means "place a wall here": a horizontal groove gives a horizontal
wall, a vertical groove a vertical wall.
"""

GROOVE = 0.28   # groove width as a fraction of a square


class BoardGeometry:
    def __init__(self, n, width, height, margin=26):
        self.n = n
        self.margin = margin
        side = max(50, min(width, height) - 2 * margin)
        # side = n * s + (n - 1) * g * s
        self.s = side / (n + (n - 1) * GROOVE)
        self.g = self.s * GROOVE
        self.step = self.s + self.g
        board = n * self.s + (n - 1) * self.g
        self.x0 = (width - board) / 2
        self.y0 = (height - board) / 2
        self.board = board

    # squares ------------------------------------------------------------
    def cell_rect(self, cell):
        r, c = divmod(cell, self.n)
        x = self.x0 + c * self.step
        y = self.y0 + r * self.step
        return x, y, x + self.s, y + self.s

    def cell_center(self, cell):
        x1, y1, x2, y2 = self.cell_rect(cell)
        return (x1 + x2) / 2, (y1 + y2) / 2

    # walls --------------------------------------------------------------
    def wall_rect(self, kind, anchor):
        """Rectangle of a wall that sits on the corner point `anchor`."""
        m = self.n - 1
        r, c = divmod(anchor, m)
        if kind == 'H':
            x1 = self.x0 + c * self.step
            y1 = self.y0 + r * self.step + self.s
            return x1, y1, x1 + 2 * self.s + self.g, y1 + self.g
        x1 = self.x0 + c * self.step + self.s
        y1 = self.y0 + r * self.step
        return x1, y1, x1 + self.g, y1 + 2 * self.s + self.g

    def wall_center(self, kind, anchor):
        x1, y1, x2, y2 = self.wall_rect(kind, anchor)
        return (x1 + x2) / 2, (y1 + y2) / 2

    # clicks -------------------------------------------------------------
    def hit_test(self, x, y, prefer='H'):
        """What is under the mouse?

        Returns ('cell', cell), ('wall', kind, anchor) or None.
        At a groove crossing (both grooves) the `prefer` orientation is used.
        """
        n = self.n
        fx = (x - self.x0) / self.step      # column position in "steps"
        fy = (y - self.y0) / self.step
        if fx < 0 or fy < 0 or fx >= n or fy >= n:
            return None
        col, row = int(fx), int(fy)
        in_col_groove = (fx - col) * self.step > self.s     # right of a square
        in_row_groove = (fy - row) * self.step > self.s     # below a square
        if col >= n - 1 and in_col_groove:
            return None
        if row >= n - 1 and in_row_groove:
            return None
        if not in_col_groove and not in_row_groove:
            return ('cell', row * n + col)

        if in_row_groove and in_col_groove:
            kind = prefer
        else:
            kind = 'H' if in_row_groove else 'V'
        m = n - 1
        if kind == 'H':
            # wall between rows `row` and row+1; pick the two columns nearest the mouse
            r = min(row, m - 1)
            c = int(round(fx - 1.0 + GROOVE / 2 / (1 + GROOVE)))
            c = max(0, min(m - 1, c if not in_col_groove else col))
        else:
            c = min(col, m - 1)
            r = int(round(fy - 1.0 + GROOVE / 2 / (1 + GROOVE)))
            r = max(0, min(m - 1, r if not in_row_groove else row))
        return ('wall', kind, r * m + c)

    def label_positions(self):
        """Where to write the column letters and row numbers."""
        cols = [(self.x0 + c * self.step + self.s / 2, self.y0 + self.board + self.margin * 0.45,
                 chr(ord('a') + c)) for c in range(self.n)]
        rows = [(self.x0 - self.margin * 0.45, self.y0 + r * self.step + self.s / 2,
                 str(self.n - r)) for r in range(self.n)]
        return cols, rows
