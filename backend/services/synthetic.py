"""Synthetic data generation service.
Provides SMOTE nearest-neighbor minority class oversampling for imbalanced classification
and statistical Gaussian Copula sampling for tabular datasets preserving marginal distributions,
numerical min/max/means/stds, and categorical proportions.
"""
from typing import Any, Dict, List, Optional, Tuple, Union
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler


class GaussianCopulaSynthesizer:
    """Statistical distribution / Gaussian copula synthesizer for tabular datasets.
    Preserves marginal distributions, numerical min/max/means/stds, and categorical proportions.
    """

    def __init__(self, random_state: int = 42):
        self.random_state = random_state
        self.columns: List[str] = []
        self.marginals: Dict[str, Dict[str, Any]] = {}
        self.R: Optional[np.ndarray] = None
        self.L: Optional[np.ndarray] = None
        self.fitted: bool = False

    def fit(self, df: pd.DataFrame) -> "GaussianCopulaSynthesizer":
        if df.empty:
            raise ValueError("Cannot fit synthesizer on empty DataFrame")

        self.columns = list(df.columns)
        n_rows = len(df)
        z_cols = []
        rng = np.random.default_rng(self.random_state)

        for col in self.columns:
            series = df[col]
            is_num = pd.api.types.is_numeric_dtype(series)

            if is_num and series.nunique() > 5:
                clean_s = series.dropna()
                if clean_s.empty:
                    # All nulls
                    vals = np.zeros(n_rows)
                    marg = {
                        "type": "numeric",
                        "is_int": False,
                        "min": 0.0,
                        "max": 0.0,
                        "mean": 0.0,
                        "std": 0.0,
                        "values": vals,
                        "has_nans": True,
                        "nan_ratio": 1.0,
                    }
                    u = np.linspace(0.001, 0.999, n_rows)
                else:
                    is_int = pd.api.types.is_integer_dtype(series)
                    min_val = float(clean_s.min())
                    max_val = float(clean_s.max())
                    mean_val = float(clean_s.mean())
                    std_val = float(clean_s.std()) if len(clean_s) > 1 else 0.0
                    nan_ratio = float(series.isna().mean())

                    # If column is constant
                    if min_val == max_val or std_val == 0.0:
                        vals = clean_s.to_numpy()
                        u = rng.uniform(0.01, 0.99, size=n_rows)
                    else:
                        vals = clean_s.to_numpy()
                        # Rank-based empirical CDF for uniform marginals
                        filled = series.fillna(mean_val)
                        ranks = filled.rank(method="average").to_numpy()
                        u = ranks / (n_rows + 1.0)

                    marg = {
                        "type": "numeric",
                        "is_int": is_int,
                        "min": min_val,
                        "max": max_val,
                        "mean": mean_val,
                        "std": std_val,
                        "values": vals,
                        "has_nans": series.isna().any(),
                        "nan_ratio": nan_ratio,
                    }
                self.marginals[col] = marg
                u = np.clip(u, 1e-6, 1.0 - 1e-6)
                z = stats.norm.ppf(u)
            else:
                # Categorical / discrete column
                orig_dtype = series.dtype
                has_missing = series.isna().any()
                filled_series = series.fillna("__missing__") if has_missing else series
                vc = filled_series.value_counts(normalize=True)
                cats = list(vc.index)
                probs = list(vc.values)
                cum_probs = np.cumsum([0.0] + probs)
                cum_probs[-1] = 1.0

                cat_to_range = {
                    cat: (cum_probs[i], cum_probs[i + 1]) for i, cat in enumerate(cats)
                }
                u_vals = np.array(
                    [
                        rng.uniform(
                            cat_to_range[v][0] + 1e-5,
                            cat_to_range[v][1] - 1e-5,
                        )
                        for v in filled_series
                    ]
                )
                u_vals = np.clip(u_vals, 1e-6, 1.0 - 1e-6)
                z = stats.norm.ppf(u_vals)

                self.marginals[col] = {
                    "type": "categorical",
                    "cats": cats,
                    "cum_probs": cum_probs,
                    "orig_dtype": orig_dtype,
                    "has_missing": has_missing,
                    "proportions": {str(cat): float(p) for cat, p in zip(cats, probs)},
                }

            z_cols.append(z)

        Z = np.column_stack(z_cols)
        # Compute correlation matrix of latent Gaussian variables
        R = np.corrcoef(Z, rowvar=False)
        R = np.nan_to_num(R, nan=0.0)
        np.fill_diagonal(R, 1.0)
        R = (R + R.T) / 2.0

        # Positive semi-definite projection
        eigvals, eigvecs = np.linalg.eigh(R)
        eigvals = np.maximum(eigvals, 1e-5)
        R_psd = eigvecs @ np.diag(eigvals) @ eigvecs.T
        diag_sqrt = np.sqrt(np.diag(R_psd))
        diag_sqrt[diag_sqrt == 0] = 1.0
        R_psd = R_psd / np.outer(diag_sqrt, diag_sqrt)

        self.R = R_psd
        # Cholesky decomposition for sampling
        eps = 1e-6
        self.L = np.linalg.cholesky(self.R + eps * np.eye(len(self.columns)))
        self.fitted = True
        return self

    def sample(self, n_samples: int = 100) -> pd.DataFrame:
        if not self.fitted or self.L is None:
            raise ValueError("Synthesizer must be fitted before sampling")
        if n_samples <= 0:
            raise ValueError("n_samples must be positive")

        rng = np.random.default_rng(self.random_state)
        d = len(self.columns)
        # Latent Gaussian draws
        standard_normals = rng.standard_normal((n_samples, d))
        Z_synth = standard_normals @ self.L.T
        # Uniform marginals
        U_synth = stats.norm.cdf(Z_synth)

        data = {}
        for idx, col in enumerate(self.columns):
            meta = self.marginals[col]
            u_col = U_synth[:, idx]

            if meta["type"] == "numeric":
                vals = meta["values"]
                if len(vals) == 0 or meta["min"] == meta["max"]:
                    sampled = np.full(n_samples, meta["min"])
                else:
                    sampled = np.quantile(vals, u_col, method="linear")
                    if meta["is_int"]:
                        sampled = np.round(sampled).astype(int)
                    sampled = np.clip(sampled, meta["min"], meta["max"])

                data[col] = sampled
            else:
                cats = meta["cats"]
                cum_probs = meta["cum_probs"]
                cat_indices = np.searchsorted(cum_probs[1:], u_col)
                cat_indices = np.clip(cat_indices, 0, len(cats) - 1)
                sampled_cats = [cats[i] for i in cat_indices]
                if meta.get("has_missing"):
                    sampled_cats = [np.nan if c == "__missing__" else c for c in sampled_cats]
                orig_dtype = meta.get("orig_dtype")
                try:
                    data[col] = pd.Series(sampled_cats, dtype=orig_dtype)
                except Exception:
                    data[col] = sampled_cats

        return pd.DataFrame(data, columns=self.columns)


class SMOTESynthesizer:
    """SMOTE / nearest-neighbor minority class oversampling for imbalanced classification."""

    def __init__(self, k_neighbors: int = 5, random_state: int = 42):
        self.k_neighbors = k_neighbors
        self.random_state = random_state
        self.fitted = False
        self.df: Optional[pd.DataFrame] = None
        self.target_col: Optional[str] = None
        self.class_counts: Dict[Any, int] = {}
        self.majority_class: Any = None
        self.minority_classes: List[Any] = []
        self.num_cols: List[str] = []
        self.cat_cols: List[str] = []

    def fit(self, df: pd.DataFrame, target_col: str) -> "SMOTESynthesizer":
        if df.empty:
            raise ValueError("Cannot fit SMOTE on empty DataFrame")
        if target_col not in df.columns:
            raise ValueError(f"Target column '{target_col}' not found in DataFrame")

        self.df = df.copy()
        self.target_col = target_col
        series = df[target_col]

        counts = series.value_counts().to_dict()
        if len(counts) < 2:
            raise ValueError(f"Classification target must have at least 2 distinct classes, found {len(counts)}")

        self.class_counts = counts
        sorted_classes = sorted(counts.items(), key=lambda x: x[1], reverse=True)
        self.majority_class = sorted_classes[0][0]
        majority_count = sorted_classes[0][1]

        self.minority_classes = [cls for cls, count in sorted_classes if count < majority_count]
        if not self.minority_classes:
            # Classes are already balanced; consider all non-first classes or all classes
            self.minority_classes = [cls for cls, count in sorted_classes[1:]] or [sorted_classes[0][0]]

        features = [c for c in df.columns if c != target_col]
        self.num_cols = [c for c in features if pd.api.types.is_numeric_dtype(df[c])]
        self.cat_cols = [c for c in features if c not in self.num_cols]

        self.fitted = True
        return self

    def sample(self, n_samples: Optional[int] = None, balance: bool = True) -> pd.DataFrame:
        if not self.fitted or self.df is None or self.target_col is None:
            raise ValueError("SMOTE synthesizer must be fitted before sampling")

        rng = np.random.default_rng(self.random_state)
        majority_count = max(self.class_counts.values())
        
        # Determine how many synthetic rows to generate per minority class
        target_counts: Dict[Any, int] = {}
        if n_samples is not None and n_samples > 0:
            # Proportional distribution of requested n_samples across minority classes
            deficits = {cls: max(1, majority_count - self.class_counts.get(cls, 0)) for cls in self.minority_classes}
            total_deficit = sum(deficits.values()) or 1
            allocated = 0
            for i, cls in enumerate(self.minority_classes):
                if i == len(self.minority_classes) - 1:
                    target_counts[cls] = max(1, n_samples - allocated)
                else:
                    portion = int(round(n_samples * (deficits[cls] / total_deficit)))
                    target_counts[cls] = portion
                    allocated += portion
        else:
            # Default: balance minority classes up to majority_count
            for cls in self.minority_classes:
                deficit = majority_count - self.class_counts.get(cls, 0)
                target_counts[cls] = max(0, deficit)

        synthetic_rows = []

        for cls in self.minority_classes:
            cls_needed = target_counts.get(cls, 0)
            if cls_needed <= 0:
                continue

            cls_df = self.df[self.df[self.target_col] == cls]
            n_cls = len(cls_df)
            if n_cls == 0:
                continue

            # Prepare distance matrix features for NN
            if self.num_cols:
                med = cls_df[self.num_cols].median().fillna(0.0)
                X_num = cls_df[self.num_cols].fillna(med).fillna(0.0).to_numpy()
                if n_cls > 1:
                    scaler = StandardScaler()
                    X_scaled = scaler.fit_transform(X_num)
                    X_scaled = np.nan_to_num(X_scaled, nan=0.0)
                else:
                    X_scaled = np.nan_to_num(X_num, nan=0.0)
            else:
                # If only categorical, use dummy indices
                X_scaled = np.zeros((n_cls, 1))

            k = min(self.k_neighbors, n_cls - 1)
            if k >= 1:
                nbrs = NearestNeighbors(n_neighbors=k + 1, metric="euclidean").fit(X_scaled)
                distances, indices = nbrs.kneighbors(X_scaled)
            else:
                indices = None

            for _ in range(cls_needed):
                idx = int(rng.integers(0, n_cls))
                sample = cls_df.iloc[idx]

                if indices is not None and k >= 1:
                    # Pick random neighbor among the k neighbors (skipping index 0 which is self)
                    neighbor_slot = int(rng.integers(1, k + 1))
                    nn_idx = indices[idx][neighbor_slot]
                    neighbor = cls_df.iloc[nn_idx]
                else:
                    # Single sample fallback: slight jitter or duplicate
                    neighbor = sample

                new_row = {}
                lam = float(rng.uniform(0.0, 1.0))

                for col in self.num_cols:
                    val_s = sample[col]
                    val_n = neighbor[col]
                    if pd.isna(val_s) and pd.isna(val_n):
                        new_row[col] = np.nan
                    elif pd.isna(val_s):
                        new_row[col] = val_n
                    elif pd.isna(val_n):
                        new_row[col] = val_s
                    else:
                        interpolated = float(val_s) + lam * (float(val_n) - float(val_s))
                        if pd.api.types.is_integer_dtype(self.df[col]):
                            interpolated = int(round(interpolated))
                        new_row[col] = interpolated

                for col in self.cat_cols:
                    val_s = sample[col]
                    val_n = neighbor[col]
                    new_row[col] = rng.choice([val_s, val_n])

                new_row[self.target_col] = cls
                synthetic_rows.append(new_row)

        if not synthetic_rows:
            return pd.DataFrame(columns=self.df.columns)

        synth_df = pd.DataFrame(synthetic_rows, columns=self.df.columns)
        return synth_df


def compute_distribution_summary(
    original_df: pd.DataFrame,
    synthetic_df: pd.DataFrame,
    target_col: Optional[str] = None,
) -> Dict[str, Any]:
    """Computes comparison summary between original and synthetic distributions."""
    orig_rows = len(original_df)
    synth_rows = len(synthetic_df)

    numerical_stats = []
    categorical_stats = []

    for col in original_df.columns:
        if pd.api.types.is_numeric_dtype(original_df[col]):
            s_orig = pd.to_numeric(original_df[col], errors='coerce').dropna()
            s_synth = (
                pd.to_numeric(synthetic_df[col], errors='coerce').dropna()
                if col in synthetic_df
                else pd.Series([], dtype=float)
            )

            orig_mean = round(float(s_orig.mean()), 4) if len(s_orig) > 0 else 0.0
            synth_mean = round(float(s_synth.mean()), 4) if len(s_synth) > 0 else 0.0
            orig_std = round(float(s_orig.std()), 4) if len(s_orig) > 1 else 0.0
            synth_std = round(float(s_synth.std()), 4) if len(s_synth) > 1 else 0.0
            orig_min = round(float(s_orig.min()), 4) if len(s_orig) > 0 else 0.0
            synth_min = round(float(s_synth.min()), 4) if len(s_synth) > 0 else 0.0
            orig_max = round(float(s_orig.max()), 4) if len(s_orig) > 0 else 0.0
            synth_max = round(float(s_synth.max()), 4) if len(s_synth) > 0 else 0.0

            numerical_stats.append({
                "feature": col,
                "orig_mean": orig_mean,
                "synth_mean": synth_mean,
                "orig_std": orig_std,
                "synth_std": synth_std,
                "orig_min": orig_min,
                "synth_min": synth_min,
                "orig_max": orig_max,
                "synth_max": synth_max,
            })
        else:
            orig_counts = original_df[col].astype(str).value_counts(normalize=True).head(10).to_dict()
            synth_counts = synthetic_df[col].astype(str).value_counts(normalize=True).head(10).to_dict() if col in synthetic_df else {}
            categorical_stats.append({
                "feature": col,
                "orig_proportions": {k: round(float(v), 4) for k, v in orig_counts.items()},
                "synth_proportions": {k: round(float(v), 4) for k, v in synth_counts.items()},
            })

    summary: Dict[str, Any] = {
        "original_rows": orig_rows,
        "synthetic_rows": synth_rows,
        "augmented_rows": orig_rows + synth_rows,
        "numerical_metrics": numerical_stats,
        "categorical_metrics": categorical_stats,
    }

    if target_col and target_col in original_df.columns:
        orig_classes = original_df[target_col].value_counts().to_dict()
        synth_classes = synthetic_df[target_col].value_counts().to_dict() if target_col in synthetic_df else {}
        augmented_classes = dict(orig_classes)
        for k, v in synth_classes.items():
            augmented_classes[k] = augmented_classes.get(k, 0) + v

        summary["class_balance"] = {
            "target": target_col,
            "orig_counts": {str(k): int(v) for k, v in orig_classes.items()},
            "synth_counts": {str(k): int(v) for k, v in synth_classes.items()},
            "augmented_counts": {str(k): int(v) for k, v in augmented_classes.items()},
        }

    return summary


def augment_dataset(original_df: pd.DataFrame, synthetic_df: pd.DataFrame) -> pd.DataFrame:
    """Concatenate original and synthetic rows, preserving column alignment."""
    augmented = pd.concat([original_df, synthetic_df], ignore_index=True)
    return augmented


def generate_synthetic(
    df: pd.DataFrame,
    method: str = "distribution",
    n_samples: Optional[int] = 100,
    target_col: Optional[str] = None,
    k_neighbors: int = 5,
    random_state: int = 42,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Generate synthetic data using either statistical distribution (Gaussian Copula) sampling
    or SMOTE nearest-neighbor minority oversampling.

    Returns:
        (synthetic_df, summary_statistics)
    """
    if df.empty:
        raise ValueError("Provided dataset is empty")

    method_clean = (method or "distribution").strip().lower()

    if method_clean in {"smote", "oversampling"}:
        if not target_col or target_col not in df.columns:
            # Auto-detect target column if categorical or binary
            candidates = [c for c in df.columns if df[c].nunique() in range(2, 10)]
            if candidates:
                target_col = candidates[-1]
            else:
                raise ValueError("Target column is required for SMOTE minority oversampling")

        synthesizer = SMOTESynthesizer(k_neighbors=k_neighbors, random_state=random_state)
        synthesizer.fit(df, target_col=target_col)
        synthetic_df = synthesizer.sample(n_samples=n_samples)
    elif method_clean in {"distribution", "copula", "gaussian_copula"}:
        samples_to_gen = n_samples if (n_samples is not None and n_samples > 0) else len(df)
        synthesizer = GaussianCopulaSynthesizer(random_state=random_state)
        synthesizer.fit(df)
        synthetic_df = synthesizer.sample(n_samples=samples_to_gen)
    else:
        raise ValueError(f"Unsupported synthetic generation method: '{method}'. Choose 'distribution' or 'smote'")

    summary = compute_distribution_summary(df, synthetic_df, target_col=target_col)
    summary["method"] = method_clean
    return synthetic_df, summary
