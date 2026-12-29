"""Draws how quality moves over the years, as an SVG for the documentation."""

from html import escape

LAST_YEAR = "2025"  # credit reporting text nearly stops in 2026, see docs/DATA.md
WIDTH, HEIGHT = 760, 380
LEFT, RIGHT, TOP, BOTTOM = 56, 196, 74, 44
LOW, HIGH = 0.68, 0.82
BLUE, ORANGE = "#257de0", "#f47230"
INK, SOFT, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def every_january(results: list[dict]) -> dict[str, float]:
    """For each quarter, the score of the model that was retrained in January of that year."""
    found = {}
    for result in results:
        year = result["until"][:4]
        if result["until"] == f"{year}-01-01" and year <= LAST_YEAR:
            found |= {p["start"]: p["macro_f1"] for p in result["held_out"] if p["start"][:4] == year}
    return found


def quality_chart(results: list[dict]) -> str:
    if not results:
        raise ValueError("There is nothing to draw. Run: triage replay offline")
    never = {p["start"]: p["macro_f1"] for p in results[0]["held_out"] if p["start"][:4] <= LAST_YEAR}
    january = every_january(results)
    quarters = sorted(never)

    def x(quarter: str) -> float:
        return LEFT + quarters.index(quarter) * (WIDTH - LEFT - RIGHT) / max(len(quarters) - 1, 1)

    def y(score: float) -> float:
        return TOP + (HIGH - score) / (HIGH - LOW) * (HEIGHT - TOP - BOTTOM)

    end = WIDTH - RIGHT
    parts = [
        _text(LEFT - 40, 26, "Retraining keeps the classifier from getting worse", INK, 17, "600"),
        _text(LEFT - 40, 48, "Macro F1 by quarter on the even test set. The axis starts at 0.68.", SOFT, 13),
    ]
    for tick in (0.70, 0.74, 0.78, 0.82):
        parts.append(f'<path d="M{LEFT} {y(tick):.1f}H{end}" stroke="{GRID}"/>')
        parts.append(_text(LEFT - 10, y(tick) + 4, f"{tick:.2f}", SOFT, 12, anchor="end"))
    parts.append(f'<path d="M{LEFT} {HEIGHT - BOTTOM}H{end}" stroke="{AXIS}"/>')
    for quarter in quarters:
        if quarter.endswith("-01-01"):
            parts.append(_text(x(quarter), HEIGHT - BOTTOM + 20, quarter[:4], SOFT, 12, anchor="middle"))
    for name, scores, color in (("Never retrained", never, BLUE), ("Retrained every January", january, ORANGE)):
        points = " ".join(f"{x(q):.1f},{y(s):.1f}" for q, s in sorted(scores.items()))
        parts.append(
            f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2" '
            'stroke-linejoin="round" stroke-linecap="round"/>'
        )
        last = max(scores)
        at_x, at_y = x(last), y(scores[last])
        parts.append(f'<circle cx="{at_x:.1f}" cy="{at_y:.1f}" r="4" fill="{color}"/>')
        parts.append(_text(at_x + 12, at_y - 2, name, INK, 13, "600"))
        parts.append(_text(at_x + 12, at_y + 15, f"{scores[last]:.2f}", SOFT, 13))
    body = "\n".join([f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#ffffff"/>', *parts])
    size = f'viewBox="0 0 {WIDTH} {HEIGHT}" font-family="system-ui, sans-serif"'
    return f'<svg xmlns="http://www.w3.org/2000/svg" role="img" {size}>\n{body}\n</svg>\n'


def _text(x: float, y: float, words: str, color: str, size: int, weight: str = "400", anchor: str = "start") -> str:
    place = f'x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}"'
    return f'<text {place} fill="{color}" font-size="{size}" font-weight="{weight}">{escape(words)}</text>'
