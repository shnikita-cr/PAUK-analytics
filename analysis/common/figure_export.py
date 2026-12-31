"""Save presentation copies of displayed Matplotlib figures."""

import re
from itertools import count
from pathlib import Path

import matplotlib.pyplot as plt

_directory: Path | None = None
_numbers = count(1)


def configure_figure_export(root: Path, stage: str, notebook: str) -> Path:
    global _directory, _numbers
    _directory = root / "data" / "figures" / stage / notebook
    _directory.mkdir(parents=True, exist_ok=True)
    for stale in _directory.glob("*.jpg"):
        stale.unlink()  # a rerun must not leave figures of a previous naming behind
    _numbers = count(1)
    return _directory


def show_figures() -> None:
    if _directory is not None:
        for number in plt.get_fignums():
            fig = plt.figure(number)
            title = fig.get_suptitle() or next((ax.get_title() for ax in fig.axes if ax.get_title()), "figure")
            slug = re.sub(r"[^\w-]+", "_", title, flags=re.UNICODE).strip("_")[:90] or "figure"
            path = _directory / f"{next(_numbers):03d}_{slug}.jpg"
            fig.savefig(path, format="jpeg", dpi=300, facecolor="white", bbox_inches="tight",
                        pad_inches=.12, pil_kwargs={"quality": 95, "subsampling": 0})
    plt.show()
