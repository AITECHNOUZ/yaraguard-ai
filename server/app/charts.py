"""Grafik (PNG): teri harorati, namlik, bog'lam holati."""
from __future__ import annotations

import io
from datetime import timezone

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

from .analysis import Point  # noqa: E402

C_SKIN, C_BASE, C_RH, C_AIR, C_EL = "#d1495b", "#8a8f98", "#2e86ab", "#f18f01", "#3b8f5a"


def render_chart(points: list[Point], tz, title: str, baseline: float | None = None) -> bytes:
    fig, axes = plt.subplots(3, 1, figsize=(8, 7.2), sharex=True,
                             gridspec_kw={"height_ratios": [2.2, 2.0, 1.0]})
    fig.subplots_adjust(left=0.1, right=0.9, top=0.92, bottom=0.11, hspace=0.12)
    fig.suptitle(title, fontsize=12, fontweight="bold", x=0.1, ha="left")
    for ax in axes:
        ax.grid(alpha=0.25)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)

    def tl(p: Point):
        return p.t.replace(tzinfo=timezone.utc).astimezone(tz)

    sk = [(tl(p), p.skin_c) for p in points if p.skin_c is not None]
    if sk:
        axes[0].plot([a for a, _ in sk], [b for _, b in sk], color=C_SKIN, lw=1.8, label="Teri harorati")
    if baseline is not None:
        axes[0].axhline(baseline, color=C_BASE, ls="--", lw=1, label=f"Shaxsiy me'yor {baseline:.1f} °C")
    axes[0].set_ylabel("°C")
    axes[0].legend(loc="upper left", fontsize=8, frameon=False)

    rh = [(tl(p), p.rh) for p in points if p.rh is not None]
    if rh:
        axes[1].plot([a for a, _ in rh], [b for _, b in rh], color=C_RH, lw=1.8, label="Namlik (bog'lam osti)")
    axes[1].set_ylabel("% RH", color=C_RH)
    axes[1].set_ylim(0, 102)
    ax2 = axes[1].twinx()
    air = [(tl(p), p.air_c) for p in points if p.air_c is not None]
    if air:
        ax2.plot([a for a, _ in air], [b for _, b in air], color=C_AIR, lw=1.2, alpha=0.8, label="Havo harorati")
    ax2.set_ylabel("°C", color=C_AIR)
    ax2.spines["top"].set_visible(False)
    h1, l1 = axes[1].get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    axes[1].legend(h1 + h2, l1 + l2, loc="lower left", fontsize=8, frameon=False)

    el = [(tl(p), p.electrode_state) for p in points if p.electrode_state >= 0]
    if el:
        axes[2].step([a for a, _ in el], [b for _, b in el], where="post", color=C_EL, lw=1.8)
    axes[2].set_yticks([0, 1, 2, 3], ["quruq", "nam", "ho'l", "juda\nho'l"], fontsize=8)
    axes[2].set_ylim(-0.3, 3.3)
    axes[2].set_ylabel("Bog'lam")
    axes[2].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M\n%d.%m", tz=tz))

    if not points:
        axes[0].text(0.5, 0.5, "Ma'lumot yo'q", transform=axes[0].transAxes, ha="center", va="center")
    fig.text(0.1, 0.008, "YaraGuard AI — monitoring, tashxis emas", fontsize=7, color="#777")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130)
    plt.close(fig)
    return buf.getvalue()
