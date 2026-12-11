"""Pick the screen the GUI should occupy when the game uses another one.

Pure geometry only: the GUI passes ``QScreen.geometry()`` rectangles in, so the
same logic is unit-testable without a display server.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

Rect = tuple[int, int, int, int]  # x, y, width, height


@dataclass(frozen=True)
class ScreenInfo:
    x: int
    y: int
    width: int
    height: int
    primary: bool = False

    @property
    def rect(self) -> Rect:
        return (self.x, self.y, self.width, self.height)

    @property
    def area(self) -> int:
        return max(0, self.width) * max(0, self.height)


def _intersection(a: Rect, b: Rect) -> int:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    left, top = max(ax, bx), max(ay, by)
    right, bottom = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    if right <= left or bottom <= top:
        return 0
    return (right - left) * (bottom - top)


def _center(rect: Rect) -> tuple[float, float]:
    x, y, w, h = rect
    return x + w / 2.0, y + h / 2.0


def _contains(rect: Rect, point: tuple[float, float]) -> bool:
    x, y, w, h = rect
    px, py = point
    return x <= px < x + w and y <= py < y + h


def screen_for_rect(game_rect: Rect, screens: Sequence[ScreenInfo]) -> int | None:
    """Index of the screen holding the window centre, else the largest overlap."""
    if not screens:
        return None
    point = _center(game_rect)
    for index, screen in enumerate(screens):
        if _contains(screen.rect, point):
            return index
    overlaps = [(_intersection(game_rect, screen.rect), index)
                for index, screen in enumerate(screens)]
    best = max(overlaps, default=(0, -1))
    return best[1] if best[0] > 0 else None


def choose_target(game_rect: Rect | None,
                  screens: Iterable[ScreenInfo]) -> int | None:
    """Screen index for the GUI: a screen the game is not using.

    ``None`` means "do not move": single monitor, no game window, or a game
    rectangle that intersects no screen.
    """
    screens = list(screens)
    if len(screens) < 2 or game_rect is None:
        return None
    game_screen = screen_for_rect(game_rect, screens)
    if game_screen is None:
        return None
    candidates = [(screen.area, index) for index, screen in enumerate(screens)
                  if index != game_screen]
    if not candidates:
        return None
    candidates.sort(key=lambda item: (-item[0], item[1]))
    return candidates[0][1]


def choose_free_screen(game_rect: Rect | None,
                       screens: Iterable[ScreenInfo]) -> int | None:
    """Screen for the GUI when dual monitors exist.

    With a game window: the screen the game does not use.  Without one: the
    largest non-primary screen, so a launched GUI never covers the game's
    primary display.  A single monitor (or none) returns ``None``: no move.
    """
    screens = list(screens)
    if len(screens) < 2:
        return None
    if game_rect is not None:
        target = choose_target(game_rect, screens)
        if target is not None:
            return target
    candidates = [(screen.area, index) for index, screen in enumerate(screens)
                  if not screen.primary]
    if not candidates:
        return None
    candidates.sort(key=lambda item: (-item[0], item[1]))
    return candidates[0][1]
