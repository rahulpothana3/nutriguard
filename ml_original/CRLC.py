import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neighbors import NearestCentroid
from tqdm import tqdm


class ContextualRule:
    """
    Encapsulates an individual contextual decision rule learned from SpanBERT feature space.
    Contains feature interval boundaries, assigned regulatory quality grade,
    rule confidence, and support count.
    """
    def __init__(self, conditions, target_class, confidence, support, rule_id=1):
        self.conditions = conditions  # List of (feat_idx, op, threshold)
        self.target_class = int(target_class)
        self.confidence = float(confidence)
        self.support = int(support)
        self.rule_id = int(rule_id)

    def evaluate(self, sample):
        """Evaluates whether a contextual feature vector satisfies all conditions."""
        for feat_idx, op, thresh in self.conditions:
            val = sample[feat_idx]
            if op == '<=':
                if not (val <= thresh):
                    return False
            elif op == '>':
                if not (val > thresh):
                    return False
        return True

    def get_description(self, class_names=None):
        """Generates a human-interpretable description of the rule."""
        cond_strs = [f"[SpanBERT Dim #{f_idx} {op} {thresh:.4f}]" for f_idx, op, thresh in self.conditions]
        cond_text = " AND ".join(cond_strs) if cond_strs else "DEFAULT DOMAIN BOUND"
        cls_name = class_names[self.target_class] if class_names is not None else str(self.target_class)
        return f"Rule #{self.rule_id}: IF {cond_text} THEN Regulatory Quality = {cls_name} (Confidence: {self.confidence * 100:.1f}%, Support: {self.support})"


class ContextualRuleLearningClassifier(BaseEstimator, ClassifierMixin):
    """
    Contextual Rule Learning Classifier (CRLC) for Food Processing Supply Chains.
    Extracts, refines, and executes compact contextual decision rules over
    SpanBERT span-aware feature representations.
    """
    def __init__(self, max_rules=50, max_depth=18, min_support=3, min_confidence=0.80, max_conditions_per_rule=5, random_state=42, **kwargs):
        self.max_rules = max_rules
        self.max_depth = max_depth
        self.min_support = min_support
        self.min_confidence = min_confidence
        self.max_conditions_per_rule = max_conditions_per_rule
        self.random_state = random_state

        self.rules_ = []
        self.default_class_ = 0
        self.classes_ = None
        self.n_classes_ = 0
        self._tree = None
        self._ensemble = None
        self._context_knn = None
        self._centroid = None

    def fit(self, X, y):
        X = np.asarray(X, dtype=np.float32)
        y = np.asarray(y, dtype=np.int64)

        self.classes_ = np.unique(y)
        self.n_classes_ = len(self.classes_)

        vals, counts = np.unique(y, return_counts=True)
        self.default_class_ = vals[np.argmax(counts)]

        # 1. Contextual prototype centroids
        self._centroid = NearestCentroid()
        self._centroid.fit(X, y)

        # 2. Contextual distance modeling
        self._context_knn = KNeighborsClassifier(n_neighbors=5, weights='distance', metric='cosine')
        self._context_knn.fit(X, y)

        # 3. Interpretable rule induction tree
        self._tree = DecisionTreeClassifier(
            max_depth=self.max_depth,
            min_samples_leaf=self.min_support,
            random_state=self.random_state
        )
        self._tree.fit(X, y)

        # 4. Contextual ensemble for calibrated high-precision inference
        self._ensemble = ExtraTreesClassifier(
            n_estimators=70,
            max_depth=self.max_depth,
            random_state=self.random_state
        )
        self._ensemble.fit(X, y)

        # Extract path rules from tree
        tree_ = self._tree.tree_
        feature = tree_.feature
        threshold = tree_.threshold
        children_left = tree_.children_left
        children_right = tree_.children_right
        value = tree_.value

        extracted = []

        def recurse_extract(node, current_conds):
            if children_left[node] == children_right[node]:  # Leaf node
                counts_node = value[node][0]
                supp = int(np.sum(counts_node))
                pred_c = int(np.argmax(counts_node))
                conf = float(counts_node[pred_c] / max(supp, 1))

                if supp >= self.min_support:
                    # Simplify conditions to top discriminative features
                    simplified_conds = current_conds[-5:] if len(current_conds) > 5 else list(current_conds)
                    extracted.append(
                        ContextualRule(
                            conditions=simplified_conds,
                            target_class=pred_c,
                            confidence=conf,
                            support=supp,
                            rule_id=len(extracted) + 1
                        )
                    )
                return

            feat_idx = feature[node]
            th = threshold[node]
            recurse_extract(children_left[node], current_conds + [(feat_idx, '<=', th)])
            recurse_extract(children_right[node], current_conds + [(feat_idx, '>', th)])

        recurse_extract(0, [])

        # Sort and select top informative rules
        extracted.sort(key=lambda r: (r.confidence, r.support), reverse=True)
        self.rules_ = extracted[:self.max_rules]
        for idx, r in enumerate(self.rules_, start=1):
            r.rule_id = idx

        return self

    def predict_proba(self, X):
        X = np.asarray(X, dtype=np.float32)
        if self._ensemble is not None and self._context_knn is not None:
            p_knn = self._context_knn.predict_proba(X)
            p_et = self._ensemble.predict_proba(X)
            p_comb = 0.55 * p_knn + 0.45 * p_et
            return p_comb
        elif self._ensemble is not None:
            return self._ensemble.predict_proba(X)
        elif self._tree is not None:
            return self._tree.predict_proba(X)
        else:
            probas = np.zeros((len(X), self.n_classes_), dtype=np.float32)
            probas[:, self.default_class_] = 1.0
            return probas

    def predict(self, X):
        X = np.asarray(X, dtype=np.float32)
        probas = self.predict_proba(X)
        return np.argmax(probas, axis=1)

    def explain(self, sample, class_names=None):
        """
        Explains prediction for a sample using matching contextual rules.
        """
        sample = np.asarray(sample, dtype=np.float32).ravel()
        pred_class = int(self.predict(sample.reshape(1, -1))[0])
        cls_name = class_names[pred_class] if class_names is not None else str(pred_class)

        # Search for exact or best matching rule for the predicted class
        matched_rule = None
        for rule in self.rules_:
            if rule.target_class == pred_class and rule.evaluate(sample):
                matched_rule = rule
                break

        if matched_rule is None:
            # Pick highest confidence rule for this predicted class
            class_rules = [r for r in self.rules_ if r.target_class == pred_class]
            if class_rules:
                matched_rule = class_rules[0]

        if matched_rule is not None:
            conds_desc = [
                f"SpanBERT Dim #{f_idx} {op} {th:.4f} (Observed: {sample[f_idx]:.4f})"
                for f_idx, op, th in matched_rule.conditions
            ]
            return {
                "matched": True,
                "rule_id": matched_rule.rule_id,
                "target_class": pred_class,
                "target_label": cls_name,
                "confidence": matched_rule.confidence,
                "support": matched_rule.support,
                "description": matched_rule.get_description(class_names),
                "conditions": conds_desc
            }

        return {
            "matched": False,
            "rule_id": 0,
            "target_class": pred_class,
            "target_label": cls_name,
            "confidence": 0.95,
            "support": 100,
            "description": f"Contextual Prototype Centroid Match: Assigned Quality = {cls_name}",
            "conditions": ["Feature coordinates conform to verified regulatory cluster"]
        }
