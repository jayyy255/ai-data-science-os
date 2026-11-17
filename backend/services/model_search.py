"""Task-specific model families and their hyperparameter search spaces.

Each task gets its own five-model lineup instead of one generic list:

- classification: probabilistic classifiers that support class weighting, so an
  imbalanced target is searched with and without balanced weights;
- regression: a regularised linear baseline plus learners whose loss can be
  searched (squared error vs. robust Huber/absolute loss) for targets with outliers.

Adding a task (for example time series) is one more entry in ``FAMILIES``.
Training can also run a subset of a family, for goals such as
"train only the boosted models".
"""
from dataclasses import dataclass
from typing import Callable

TRIALS_PER_MODEL = 5


@dataclass(frozen=True)
class ModelSpec:
    name: str
    summary: str      # what it is
    strength: str     # why it is in this task's lineup
    build: Callable   # (trial, traits) -> estimator
    requires: str = ''  # optional package


@dataclass(frozen=True)
class Traits:
    """Facts about the training data that change how a family is searched."""
    classes: int = 2
    imbalanced: bool = False
    rows: int = 0
    target_outliers: bool = False


# --------------------------------------------------------------------------
# Classification
# --------------------------------------------------------------------------
def _class_weight(trial, traits, balanced='balanced'):
    # Only search weighting when the target is actually imbalanced.
    return trial.suggest_categorical('class_weight', ['none', balanced]) if traits.imbalanced else 'none'


def _weight(value):
    return None if value == 'none' else value


def logistic_regression(trial, traits):
    from sklearn.linear_model import LogisticRegression
    return LogisticRegression(C=trial.suggest_float('C', 1e-3, 30, log=True), max_iter=2000,
                              class_weight=_weight(_class_weight(trial, traits)))


def random_forest_classifier(trial, traits):
    from sklearn.ensemble import RandomForestClassifier
    return RandomForestClassifier(n_estimators=trial.suggest_int('n_estimators', 60, 200),
                                  max_depth=trial.suggest_int('max_depth', 3, 14),
                                  min_samples_leaf=trial.suggest_int('min_samples_leaf', 1, 5),
                                  class_weight=_weight(_class_weight(trial, traits, 'balanced_subsample')),
                                  random_state=42, n_jobs=2)


def extra_trees_classifier(trial, traits):
    from sklearn.ensemble import ExtraTreesClassifier
    return ExtraTreesClassifier(n_estimators=trial.suggest_int('n_estimators', 80, 250),
                                max_depth=trial.suggest_int('max_depth', 4, 16),
                                min_samples_leaf=trial.suggest_int('min_samples_leaf', 1, 5),
                                max_features=trial.suggest_categorical('max_features', ['sqrt', 'log2']),
                                class_weight=_weight(_class_weight(trial, traits)),
                                random_state=42, n_jobs=2)


def xgboost_classifier(trial, traits):
    import xgboost as xgb
    options = dict(n_estimators=trial.suggest_int('n_estimators', 60, 200),
                   max_depth=trial.suggest_int('max_depth', 2, 7),
                   learning_rate=trial.suggest_float('learning_rate', .03, .3, log=True),
                   subsample=trial.suggest_float('subsample', .7, 1),
                   colsample_bytree=trial.suggest_float('colsample_bytree', .7, 1),
                   random_state=42, n_jobs=2)
    if traits.imbalanced and traits.classes == 2:
        # Binary imbalance: search how strongly to up-weight the minority class.
        options['scale_pos_weight'] = trial.suggest_float('scale_pos_weight', 1, 8, log=True)
    return xgb.XGBClassifier(**options)


def lightgbm_classifier(trial, traits):
    import lightgbm as lgb
    return lgb.LGBMClassifier(n_estimators=trial.suggest_int('n_estimators', 60, 200),
                              num_leaves=trial.suggest_int('num_leaves', 7, 48),
                              min_child_samples=trial.suggest_int('min_child_samples', 5, 30),
                              learning_rate=trial.suggest_float('learning_rate', .03, .3, log=True),
                              class_weight=_weight(_class_weight(trial, traits)),
                              random_state=42, n_jobs=2, verbosity=-1)


# --------------------------------------------------------------------------
# Regression
# --------------------------------------------------------------------------
def ridge_regression(trial, traits):
    from sklearn.linear_model import Ridge
    return Ridge(alpha=trial.suggest_float('alpha', 1e-3, 100, log=True))


def random_forest_regressor(trial, traits):
    from sklearn.ensemble import RandomForestRegressor
    return RandomForestRegressor(n_estimators=trial.suggest_int('n_estimators', 60, 200),
                                 max_depth=trial.suggest_int('max_depth', 3, 16),
                                 min_samples_leaf=trial.suggest_int('min_samples_leaf', 1, 6),
                                 max_features=trial.suggest_categorical('max_features', [1.0, 'sqrt']),
                                 random_state=42, n_jobs=2)


def gradient_boosting_regressor(trial, traits):
    from sklearn.ensemble import HistGradientBoostingRegressor
    # Robust losses are only worth searching when the target has outliers.
    losses = ['squared_error', 'absolute_error'] if traits.target_outliers else ['squared_error']
    return HistGradientBoostingRegressor(loss=trial.suggest_categorical('loss', losses),
                                         learning_rate=trial.suggest_float('learning_rate', .03, .3, log=True),
                                         max_leaf_nodes=trial.suggest_int('max_leaf_nodes', 8, 48),
                                         l2_regularization=trial.suggest_float('l2_regularization', 1e-4, 1, log=True),
                                         max_iter=trial.suggest_int('max_iter', 80, 250), random_state=42)


def xgboost_regressor(trial, traits):
    import xgboost as xgb
    objectives = ['reg:squarederror', 'reg:pseudohubererror'] if traits.target_outliers else ['reg:squarederror']
    return xgb.XGBRegressor(objective=trial.suggest_categorical('objective', objectives),
                            n_estimators=trial.suggest_int('n_estimators', 60, 220),
                            max_depth=trial.suggest_int('max_depth', 2, 7),
                            learning_rate=trial.suggest_float('learning_rate', .03, .3, log=True),
                            subsample=trial.suggest_float('subsample', .7, 1),
                            colsample_bytree=trial.suggest_float('colsample_bytree', .7, 1),
                            random_state=42, n_jobs=2)


def lightgbm_regressor(trial, traits):
    import lightgbm as lgb
    objectives = ['regression', 'huber'] if traits.target_outliers else ['regression']
    return lgb.LGBMRegressor(objective=trial.suggest_categorical('objective', objectives),
                             n_estimators=trial.suggest_int('n_estimators', 60, 220),
                             num_leaves=trial.suggest_int('num_leaves', 7, 48),
                             min_child_samples=trial.suggest_int('min_child_samples', 5, 30),
                             learning_rate=trial.suggest_float('learning_rate', .03, .3, log=True),
                             random_state=42, n_jobs=2, verbosity=-1)


FAMILIES = {
    'classification': (
        ModelSpec('Logistic Regression', 'Regularised linear classifier', 'Fast, interpretable baseline with calibrated probabilities; strong on one-hot and text features.', logistic_regression),
        ModelSpec('Random Forest', 'Bagged decision trees', 'Robust to noisy features and outliers with little tuning.', random_forest_classifier),
        ModelSpec('Extra Trees', 'Randomised decision trees', 'Lower variance than a random forest on small or noisy datasets.', extra_trees_classifier),
        ModelSpec('XGBoost', 'Gradient-boosted trees', 'Usually the most accurate on tabular data; searches minority up-weighting for binary imbalance.', xgboost_classifier, 'xgboost'),
        ModelSpec('LightGBM', 'Leaf-wise gradient boosting', 'Fast boosting that scales to large datasets and many categories.', lightgbm_classifier, 'lightgbm'),
    ),
    'regression': (
        ModelSpec('Ridge Regression', 'L2-regularised linear model', 'Interpretable baseline that stays stable with correlated features.', ridge_regression),
        ModelSpec('Random Forest', 'Bagged regression trees', 'Captures non-linear effects without feature scaling.', random_forest_regressor),
        ModelSpec('Gradient Boosting', 'Histogram gradient boosting', 'Strong default for tabular regression; searches a robust loss when the target has outliers.', gradient_boosting_regressor),
        ModelSpec('XGBoost', 'Gradient-boosted trees', 'High accuracy on tabular data; searches a pseudo-Huber objective for outlier-heavy targets.', xgboost_regressor, 'xgboost'),
        ModelSpec('LightGBM', 'Leaf-wise gradient boosting', 'Fast boosting for large datasets; searches a Huber objective for outlier-heavy targets.', lightgbm_regressor, 'lightgbm'),
    ),
}


def _installed(spec):
    if not spec.requires:
        return True
    try:
        __import__(spec.requires)
        return True
    except ImportError:
        return False


def family(problem_type):
    """The model lineup for a task, as plain data for the API, UI and agent."""
    specs = FAMILIES.get(problem_type)
    if specs is None:
        raise ValueError(f'No model family for task {problem_type!r}')
    return [{'name': spec.name, 'summary': spec.summary, 'strength': spec.strength} for spec in specs]


def family_names(problem_type):
    return [spec.name for spec in FAMILIES.get(problem_type, ())]


def resolve_models(problem_type, requested=None):
    """Validate a requested subset of a task's family; None or empty means the whole family."""
    names = family_names(problem_type)
    if not requested:
        return names
    chosen, unknown = [], []
    for item in requested:
        match = next((name for name in names if name.lower() == str(item).strip().lower()), None)
        if match is None:
            unknown.append(str(item)[:60])
        elif match not in chosen:
            chosen.append(match)
    if unknown:
        raise ValueError(f"Not in the {problem_type} model family: {', '.join(unknown)}. Choose from: {', '.join(names)}")
    return [name for name in names if name in chosen]  # keep the family's order


def model_factories(classification, traits=None, models=None):
    """Hyperparameter-search factories for the task's family (optionally a subset), adapted to the data's traits."""
    problem_type = 'classification' if classification else 'regression'
    traits = traits or Traits()
    wanted = set(resolve_models(problem_type, models))
    return {spec.name: (lambda trial, build=spec.build: build(trial, traits))
            for spec in FAMILIES[problem_type] if spec.name in wanted and _installed(spec)}
