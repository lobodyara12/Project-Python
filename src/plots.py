import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def _fig_to_png(fig):
    image = io.BytesIO()
    fig.savefig(image, format="png", dpi=115, facecolor="white")
    plt.close(fig)
    image.seek(0)
    return image.getvalue()


def draw_progress_chart(points, exercise_name):  # график роста весов по датам
    fig, ax = plt.subplots(figsize=(7.2, 3.8))
    if not points:
        ax.text(
            0.5,
            0.5,
            "Пока нет данных для графика.\nДобавьте первую тренировку.",
            ha="center",
            va="center",
            fontsize=11,
            color="#64748b",
        )
        ax.axis("off")
        return _fig_to_png(fig)

    labels = [p["date_label"] for p in points]
    has_weight = any(p["weight_kg"] > 0 for p in points)
    if has_weight:
        values = [p["weight_kg"] for p in points]
        y_label = "Вес, кг"
        unit = "кг"
    else:
        values = [p["reps_count"] for p in points]
        y_label = "Повторения, шт."
        unit = "повт."

    xs = list(range(len(labels)))
    ax.plot(
        xs,
        values,
        marker="o",
        markersize=7,
        linewidth=2.4,
        color="#0f766e",
        label=exercise_name,
    )
    ax.fill_between(xs, values, color="#14b8a6", alpha=0.14)

    for x, val in zip(xs, values):
        text_val = f"{val:g} {unit}"
        ax.annotate(
            text_val,
            (x, val),
            textcoords="offset points",
            xytext=(0, 9),
            ha="center",
            fontsize=8.5,
            color="#0f172a",
        )

    ax.set_title(f"Прогресс: {exercise_name}", fontsize=12.5, fontweight="bold", color="#0f172a", pad=12)
    ax.set_xlabel("Дата тренировки", fontsize=10, color="#334155")
    ax.set_ylabel(y_label, fontsize=10, color="#334155")
    ax.set_xticks(xs)
    ax.set_xticklabels(labels, fontsize=9.5)

    min_v = min(values)
    max_v = max(values)
    pad = max((max_v - min_v) * 0.25, 2.0)
    ax.set_ylim(max(0, min_v - pad), max_v + pad)
    ax.grid(True, linestyle="--", alpha=0.35, color="#94a3b8")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#cbd5e1")
    ax.spines["bottom"].set_color("#cbd5e1")

    plt.tight_layout()
    return _fig_to_png(fig)
