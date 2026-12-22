"""The trend chart, as plain SVG built on the server.

No chart library and no JavaScript: the numbers come out of SQLite and go
straight into the page.
"""

from markupsafe import Markup

WIDTH = 760
HEIGHT = 240
PAD_LEFT = 34
PAD_RIGHT = 12
PAD_TOP = 18
PAD_BOTTOM = 34


def trend_svg(weeks):
    if not weeks:
        return Markup("")

    plot_w = WIDTH - PAD_LEFT - PAD_RIGHT
    plot_h = HEIGHT - PAD_TOP - PAD_BOTTOM
    top = max(4, max(week.count for week in weeks))
    slot = plot_w / len(weeks)
    bar_w = min(46.0, slot * 0.56)

    parts = [
        f'<svg class="trend" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        f'aria-label="Applications sent per week" preserveAspectRatio="xMidYMid meet">',
        '<defs><linearGradient id="trendBar" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#7fb2ff" stop-opacity=".95"/>'
        '<stop offset="1" stop-color="#a78bfa" stop-opacity=".55"/>'
        '</linearGradient>'
        '<linearGradient id="trendBarNow" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#35e0c0" stop-opacity=".95"/>'
        '<stop offset="1" stop-color="#6ea8ff" stop-opacity=".6"/>'
        "</linearGradient></defs>",
    ]

    for step in range(5):
        y = PAD_TOP + plot_h - (plot_h * step / 4)
        parts.append(
            f'<line class="trend-grid" x1="{PAD_LEFT}" y1="{y:.1f}" x2="{WIDTH - PAD_RIGHT}" y2="{y:.1f}"/>'
        )
        parts.append(
            f'<text class="trend-tick" x="{PAD_LEFT - 10}" y="{y + 3.5:.1f}" '
            f'text-anchor="end">{round(top * step / 4)}</text>'
        )

    for index, week in enumerate(weeks):
        centre = PAD_LEFT + slot * (index + 0.5)
        height = (week.count / top) * plot_h
        x = centre - bar_w / 2
        y = PAD_TOP + plot_h - height
        if week.count:
            fill = "url(#trendBarNow)" if week.is_current else "url(#trendBar)"
            parts.append(
                f'<rect class="trend-bar" x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" '
                f'height="{height:.1f}" rx="7" fill="{fill}">'
                f"<title>{week.label}: {week.count}</title></rect>"
            )
            parts.append(
                f'<text class="trend-value" x="{centre:.1f}" y="{y - 7:.1f}" text-anchor="middle">'
                f"{week.count}</text>"
            )
        else:
            # A flat stub, so an empty week still reads as a week.
            parts.append(
                f'<rect class="trend-zero" x="{x:.1f}" y="{PAD_TOP + plot_h - 3:.1f}" '
                f'width="{bar_w:.1f}" height="3" rx="1.5"><title>{week.label}: 0</title></rect>'
            )
        parts.append(
            f'<text class="trend-label" x="{centre:.1f}" y="{HEIGHT - 12}" text-anchor="middle">'
            f"{week.label}</text>"
        )

    parts.append(
        f'<line class="trend-axis" x1="{PAD_LEFT}" y1="{PAD_TOP + plot_h}" '
        f'x2="{WIDTH - PAD_RIGHT}" y2="{PAD_TOP + plot_h}"/>'
    )
    parts.append("</svg>")
    return Markup("".join(parts))
