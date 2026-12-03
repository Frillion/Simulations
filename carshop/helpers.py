import matplotlib.pyplot as plt
import numpy as np
import scipy.stats as stats

def plot_single_metric(values, day_names, title, ylabel, color='steelblue', fmt='%.1f', ylim=None):
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bars = ax.bar(day_names, values, width=0.5, color=color)
    ax.bar_label(bars, fmt=fmt, padding=3)
    
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    if ylim:
        ax.set_ylim(ylim)
        
    plt.tight_layout()
    plt.show()

def plot_run_distribution(day_names, data_per_day, title, ylabel, color='#4C72B0', show_points=True):
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.boxplot(
        data_per_day,
        tick_labels=day_names,  # Use labels=day_names if on Matplotlib < 3.9
        patch_artist=True,
        boxprops=dict(facecolor=color, alpha=0.4)
    )

    if show_points:
        rng = np.random.default_rng(42)
        for i, values in enumerate(data_per_day, start=1):
            jitter = rng.uniform(-0.12, 0.12, size=len(values))
            ax.scatter(np.repeat(i, len(values)) + jitter, values, color=color, alpha=0.8, s=22, zorder=3)

    ax.set_title(title)
    ax.set_ylabel(ylabel)
    plt.tight_layout()
    plt.show()

def plot_qq_by_day(day_names, data_per_day, title_prefix='Q-Q Plot', color='#4C72B0'):
    num_days = len(day_names)
    fig, axes = plt.subplots(1, num_days, figsize=(4 * num_days, 4))
    if num_days == 1:
        axes = [axes]

    for ax, day, values in zip(axes, day_names, data_per_day):
        stats.probplot(values, dist="norm", plot=ax)
        ax.get_lines()[0].set_markerfacecolor(color)
        ax.get_lines()[0].set_markeredgecolor(color)
        ax.get_lines()[0].set_markersize(5)
        ax.get_lines()[1].set_color('#C44E52')
        ax.set_title(f'{title_prefix}: {day}')

    plt.tight_layout()
    plt.show()
