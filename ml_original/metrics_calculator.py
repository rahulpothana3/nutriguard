import os
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix, classification_report, roc_curve, auc
from sklearn.preprocessing import label_binarize
import numpy as np

# Plot styling with black text across all figures
plt.rcParams['text.color'] = 'black'
plt.rcParams['axes.labelcolor'] = 'black'
plt.rcParams['xtick.color'] = 'black'
plt.rcParams['ytick.color'] = 'black'
plt.rcParams['axes.edgecolor'] = 'black'
plt.rcParams['axes.linewidth'] = 1.2

# High-contrast palette for clear comparative plots
THICK_PALETTE = ["#C0392B", "#E67E22", "#27AE60", "#2980B9", "#8E44AD"]


class MetricsCalculator:
    """
    Calculates and visualizes performance metrics for regulatory safety grading algorithms.
    Supports Decision Tree (DT), K-Nearest Neighbors (KNN), Gaussian Naive Bayes (GNB),
    and Contextual Rule Learning Classifier (CRLC).
    """
    def __init__(self, labels, text_widget=None):
        self.labels = [str(lbl) for lbl in labels]
        self.text = text_widget

        self.precision = []
        self.recall = []
        self.fscore = []
        self.accuracy = []

        self.metrics_df = pd.DataFrame(columns=['Algorithm', 'Accuracy', 'Precision', 'Recall', 'F1-Score'])
        self.class_report_df = pd.DataFrame()
        self.class_performance_dfs = {}

        if not os.path.exists('results'):
            os.makedirs('results')

    def calculate_metrics(self, algorithm, predict, y_test, y_score=None):
        categories = self.labels
        predict = np.asarray(predict)
        y_test = np.asarray(y_test)

        # Overall metrics
        a = accuracy_score(y_test, predict) * 100
        p = precision_score(y_test, predict, average='macro', zero_division=0) * 100
        r = recall_score(y_test, predict, average='macro', zero_division=0) * 100
        f = f1_score(y_test, predict, average='macro', zero_division=0) * 100

        self.accuracy.append(a)
        self.precision.append(p)
        self.recall.append(r)
        self.fscore.append(f)

        metrics_entry = pd.DataFrame({
            'Algorithm': [algorithm],
            'Accuracy': [a],
            'Precision': [p],
            'Recall': [r],
            'F1-Score': [f]
        })
        self.metrics_df = pd.concat([self.metrics_df, metrics_entry], ignore_index=True)

        if self.text:
            self.text.insert('end', f"==========================================================\n")
            self.text.insert('end', f"  REGULATORY EVALUATION RESULTS: {algorithm}\n")
            self.text.insert('end', f"==========================================================\n")
            self.text.insert('end', f"  Accuracy  : {a:.2f} %\n")
            self.text.insert('end', f"  Precision : {p:.2f} %\n")
            self.text.insert('end', f"  Recall    : {r:.2f} %\n")
            self.text.insert('end', f"  F1-Score  : {f:.2f} %\n\n")

        print(f"[{algorithm}] Accuracy: {a:.2f}%, Precision: {p:.2f}%, Recall: {r:.2f}%, F1: {f:.2f}%")

        # Confusion Matrix
        conf_matrix = confusion_matrix(y_test, predict)
        CR = classification_report(
            y_test,
            predict,
            target_names=[str(c) for c in categories],
            output_dict=True,
            zero_division=0
        )

        if self.text:
            self.text.insert('end', f"[{algorithm}] Classification Report:\n")
            self.text.insert('end', classification_report(y_test, predict, target_names=[str(c) for c in categories], zero_division=0) + "\n\n")

        cr_df = pd.DataFrame(CR).transpose()
        cr_df['Algorithm'] = algorithm
        self.class_report_df = pd.concat([self.class_report_df, cr_df], ignore_index=False)

        # Per-class performance
        for category in categories:
            cat_str = str(category)
            if cat_str in CR:
                class_entry = pd.DataFrame({
                    'Algorithm': [algorithm],
                    'Precision': [CR[cat_str]['precision'] * 100],
                    'Recall': [CR[cat_str]['recall'] * 100],
                    'F1-Score': [CR[cat_str]['f1-score'] * 100],
                    'Support': [CR[cat_str]['support']]
                })

                if cat_str not in self.class_performance_dfs:
                    self.class_performance_dfs[cat_str] = pd.DataFrame(columns=['Algorithm', 'Precision', 'Recall', 'F1-Score', 'Support'])

                self.class_performance_dfs[cat_str] = pd.concat([self.class_performance_dfs[cat_str], class_entry], ignore_index=True)

        # Confusion Matrix Heatmap
        plt.figure(figsize=(7, 6))
        ax = sns.heatmap(
            conf_matrix,
            xticklabels=categories,
            yticklabels=categories,
            annot=True,
            cmap="Blues",
            fmt="g",
            cbar=False,
            annot_kws={"color": "black", "weight": "heavy", "size": 12},
            linewidths=1.5,
            linecolor="black"
        )

        ax.set_ylim([0, len(categories)])
        plt.title(f"{algorithm}\nConfusion Matrix", fontsize=13, fontweight='bold', color='black', pad=12)
        plt.ylabel('True Quality Grade', fontsize=11, fontweight='bold', color='black')
        plt.xlabel('Predicted Quality Grade', fontsize=11, fontweight='bold', color='black')
        plt.xticks(color='black', rotation=15, fontweight='bold')
        plt.yticks(color='black', rotation=0, fontweight='bold')

        plt.tight_layout()
        clean_name = algorithm.replace(' ', '_').replace('/', '_').replace('[', '').replace(']', '')
        plt.savefig(
            f"results/{clean_name}_confusion_matrix.png",
            dpi=300,
            bbox_inches='tight'
        )
        plt.close()

        # ROC Curves with High Contrast Lines
        if y_score is not None:
            try:
                class_indices = {str(c): i for i, c in enumerate(categories)}
                if isinstance(y_test[0], str):
                    y_test_num = np.array([class_indices.get(str(y), 0) for y in y_test])
                else:
                    y_test_num = np.asarray(y_test, dtype=int)

                y_test_bin = label_binarize(y_test_num, classes=range(len(categories)))
                n_classes = y_test_bin.shape[1]

                fpr = {}
                tpr = {}
                roc_auc = {}

                for i in range(n_classes):
                    fpr[i], tpr[i], _ = roc_curve(y_test_bin[:, i], y_score[:, i])
                    roc_auc[i] = auc(fpr[i], tpr[i])

                fpr["micro"], tpr["micro"], _ = roc_curve(y_test_bin.ravel(), y_score.ravel())
                roc_auc["micro"] = auc(fpr["micro"], tpr["micro"])

                plt.figure(figsize=(9, 7))
                thick_colors = ['#C0392B', '#E67E22', '#27AE60', '#2980B9', '#8E44AD']

                for i in range(n_classes):
                    plt.plot(
                        fpr[i], tpr[i],
                        color=thick_colors[i % len(thick_colors)],
                        label=f'{categories[i]} (AUC = {roc_auc[i]:.2f})',
                        linewidth=3.0
                    )

                plt.plot(
                    fpr["micro"], tpr["micro"],
                    linestyle='--', linewidth=3.5, color='#17202A',
                    label=f'Micro-average (AUC = {roc_auc["micro"]:.2f})'
                )

                plt.plot([0, 1], [0, 1], 'k:', linewidth=2.0, label='Random Guess')
                plt.title(f"{algorithm}\nROC Curves (One-vs-Rest)", fontsize=13, fontweight='bold', color='black')
                plt.xlabel("False Positive Rate", fontsize=11, fontweight='bold', color='black')
                plt.ylabel("True Positive Rate", fontsize=11, fontweight='bold', color='black')
                plt.xticks(color='black', fontweight='bold')
                plt.yticks(color='black', fontweight='bold')
                plt.legend(loc="lower right", facecolor='#FDFEFE', edgecolor='black')
                plt.grid(True, linestyle='--', alpha=0.6, linewidth=1.0)
                plt.tight_layout()
                plt.savefig(f"results/{clean_name}_roc_curve.png", dpi=300, bbox_inches='tight')
                plt.close()
            except Exception as e:
                print(f"ROC curve notice for {algorithm}: {e}")

    def plot_classification_graphs(self):
        if self.metrics_df.empty:
            return self.metrics_df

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
        plt.xlabel('Evaluation Metrics', fontsize=12, fontweight='bold', color='black')
        plt.xticks(rotation=0, color='black', fontweight='bold', fontsize=11)
        plt.yticks(color='black', fontweight='bold')
        plt.ylim(0, 110)
        plt.legend(title='Algorithms', bbox_to_anchor=(1.02, 1), loc='upper left', edgecolor='black')

        for container in ax.containers:
            ax.bar_label(container, fmt='%.1f%%', padding=4, color='black', fontsize=10, fontweight='heavy')

        os.makedirs('results', exist_ok=True)
        plt.tight_layout()
        plt.savefig('results/classifier_performance.png', dpi=300, bbox_inches='tight')
        plt.close()

        # Class-specific bar plots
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

            plt.figure(figsize=(10, 5.5))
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
            plt.close()

        melted_df_new = self.metrics_df[['Algorithm', 'Accuracy', 'Precision', 'Recall', 'F1-Score']].copy()
        melted_df_new = melted_df_new.round(2)
        return melted_df_new
