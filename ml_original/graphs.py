import os
import matplotlib.pyplot as plt
import seaborn as sns
import pandas as pd

# Global plot styling with black text across all figures
plt.rcParams['text.color'] = 'black'
plt.rcParams['axes.labelcolor'] = 'black'
plt.rcParams['xtick.color'] = 'black'
plt.rcParams['ytick.color'] = 'black'
plt.rcParams['axes.edgecolor'] = 'black'
plt.rcParams['axes.linewidth'] = 1.2

# High-contrast color palette for graphs
THICK_PALETTE = ["#C0392B", "#E67E22", "#27AE60", "#2980B9", "#8E44AD"]


class GraphPlotter:
    """
    Renders comparative performance plots for food safety regulatory grading algorithms:
    Decision Tree (DT), K-Nearest Neighbors (KNN), Gaussian Naive Bayes (GNB), and CRLC.
    """
    def __init__(self, metrics_df, class_performance_dfs):
        self.metrics_df = metrics_df
        self.class_performance_dfs = class_performance_dfs
        os.makedirs('results', exist_ok=True)

    def plot_overall_metrics(self):
        if self.metrics_df.empty:
            return

        melted_df = pd.melt(
            self.metrics_df,
            id_vars=['Algorithm'],
            value_vars=['Accuracy', 'Precision', 'Recall', 'F1-Score'],
            var_name='Parameters',
            value_name='Value'
        )

        plt.figure(figsize=(12, 6))
        ax = sns.barplot(
            x='Parameters',
            y='Value',
            hue='Algorithm',
            data=melted_df,
            palette=THICK_PALETTE[:len(self.metrics_df['Algorithm'].unique())],
            edgecolor='black',
            linewidth=1.5
        )

        plt.title('Food Processing Supply Chain - Regulatory Safety Grading Performance Comparison', fontsize=14, fontweight='heavy', color='black', pad=14)
        plt.ylabel('Score (%)', fontsize=12, fontweight='bold', color='black')
        plt.xlabel('Evaluation Parameters', fontsize=12, fontweight='bold', color='black')
        plt.xticks(rotation=0, color='black', fontweight='bold', fontsize=11)
        plt.yticks(color='black', fontweight='bold')
        plt.ylim(0, 110)
        plt.legend(title='Algorithms', bbox_to_anchor=(1.02, 1), loc='upper left', edgecolor='black')

        for container in ax.containers:
            ax.bar_label(container, fmt='%.1f%%', padding=4, color='black', fontsize=10, fontweight='heavy')

        plt.tight_layout()
        plt.savefig('results/classifier_performance.png', dpi=300, bbox_inches='tight')
        plt.show()

    def plot_class_specific_metrics(self):
        for class_name, class_df in self.class_performance_dfs.items():
            if class_df.empty:
                continue
            melted_class_df = pd.melt(
                class_df,
                id_vars=['Algorithm'],
                value_vars=['Precision', 'Recall', 'F1-Score'],
                var_name='Parameters',
                value_name='Value'
            )

            plt.figure(figsize=(11, 5.5))
            ax = sns.barplot(
                x='Parameters',
                y='Value',
                hue='Algorithm',
                data=melted_class_df,
                palette=THICK_PALETTE[:len(class_df['Algorithm'].unique())],
                edgecolor='black',
                linewidth=1.5
            )

            plt.title(f'Regulatory Safety Grade [{class_name.upper()}] Performance Comparison', fontsize=13, fontweight='heavy', color='black', pad=12)
            plt.ylabel('Score (%)', fontsize=11, fontweight='bold', color='black')
            plt.xlabel('Metrics', fontsize=11, fontweight='bold', color='black')
            plt.xticks(rotation=0, color='black', fontweight='bold', fontsize=10)
            plt.yticks(color='black', fontweight='bold')
            plt.ylim(0, 110)
            plt.legend(title='Algorithms', bbox_to_anchor=(1.02, 1), loc='upper left', edgecolor='black')

            for container in ax.containers:
                ax.bar_label(container, fmt='%.1f%%', padding=4, color='black', fontsize=9.5, fontweight='heavy')

            plt.tight_layout()
            plt.savefig(f'results/class_{class_name}_performance.png', dpi=300, bbox_inches='tight')
            plt.show()

    def plot_all(self):
        self.plot_overall_metrics()
        self.plot_class_specific_metrics()
