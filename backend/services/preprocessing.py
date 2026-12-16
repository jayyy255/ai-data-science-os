"""Shared, train-fitted preprocessing for inference and transformation previews."""
import io

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer, KNNImputer
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler, KBinsDiscretizer
from sklearn.feature_extraction.text import TfidfVectorizer

class KNNImputerPreservingNames(KNNImputer):
    """Keep feature names aligned with output when all-empty columns are retained."""
    def get_feature_names_out(self, input_features=None):
        if self.keep_empty_features and not self.add_indicator:
            names = input_features if input_features is not None else getattr(self, 'feature_names_in_', [f'x{i}' for i in range(self.n_features_in_)])
            if len(names) != self.n_features_in_:
                raise ValueError('Input feature names do not match fitted columns')
            return np.asarray(names, dtype=object)
        return super().get_feature_names_out(input_features)

class TextTfidfVectorizer(BaseEstimator, TransformerMixin):
    """TF-IDF vectorizer for tabular text columns with no network dependencies."""
    def __init__(self, prefix='text', max_features=32, ngram_range=(1, 2)):
        self.prefix = prefix
        self.max_features = max_features
        self.ngram_range = ngram_range
        self.vectorizer = None
        self.feature_names_ = None

    def fit(self, X, y=None):
        if isinstance(X, pd.DataFrame): s = X.iloc[:, 0]
        elif isinstance(X, pd.Series): s = X
        elif isinstance(X, np.ndarray): s = pd.Series(X.ravel())
        else: s = pd.Series(list(X))
        s_str = s.fillna('').astype(str).tolist()
        vec = TfidfVectorizer(
            max_features=self.max_features,
            ngram_range=self.ngram_range,
            token_pattern=r'(?u)\b\w+\b',
            sublinear_tf=True
        )
        try:
            vec.fit(s_str)
            names = vec.get_feature_names_out()
            if len(names) == 0:
                self.vectorizer = None
                self.feature_names_ = np.array([self.prefix + '_tfidf_empty'], dtype=object)
            else:
                self.vectorizer = vec
                self.feature_names_ = np.array([self.prefix + '_tfidf_' + name.replace(' ', '_') for name in names], dtype=object)
        except ValueError:
            self.vectorizer = None
            self.feature_names_ = np.array([self.prefix + '_tfidf_empty'], dtype=object)
        return self

    def transform(self, X):
        if isinstance(X, pd.DataFrame): s = X.iloc[:, 0]
        elif isinstance(X, pd.Series): s = X
        elif isinstance(X, np.ndarray): s = pd.Series(X.ravel())
        else: s = pd.Series(list(X))
        s_str = s.fillna('').astype(str).tolist()
        if self.vectorizer is None:
            return np.zeros((len(s_str), 1), dtype=float)
        res = self.vectorizer.transform(s_str)
        if hasattr(res, 'toarray'):
            return res.toarray().astype(float)
        return np.asarray(res, dtype=float)

    def get_feature_names_out(self, input_features=None):
        prefix = input_features[0] if input_features is not None and len(input_features) > 0 else self.prefix
        if self.vectorizer is not None:
            names = self.vectorizer.get_feature_names_out()
            return np.array([prefix + '_tfidf_' + name.replace(' ', '_') for name in names], dtype=object)
        return self.feature_names_ if self.feature_names_ is not None else np.array([prefix + '_tfidf_empty'], dtype=object)

class TextFeatureExtractor(BaseEstimator, TransformerMixin):
    """Text summary and structural feature extraction for unstructured columns."""
    def __init__(self, prefix='text'):
        self.prefix = prefix
        self.feature_names_ = None

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        if isinstance(X, pd.DataFrame): s = X.iloc[:, 0]
        elif isinstance(X, pd.Series): s = X
        elif isinstance(X, np.ndarray): s = pd.Series(X.ravel())
        else: s = pd.Series(list(X))
        s_str = s.fillna('').astype(str)
        char_len = s_str.str.len().to_numpy()
        word_count = s_str.map(lambda x: len(x.split())).to_numpy()
        avg_word_len = char_len / np.maximum(1, word_count)
        digit_count = s_str.str.count(r'\d').to_numpy()
        upper_count = s_str.str.count(r'[A-Z]').to_numpy()
        punct_count = s_str.str.count(r'[^\w\s]').to_numpy()
        unique_words = s_str.map(lambda x: len(set(x.lower().split()))).to_numpy()
        return np.column_stack([char_len, word_count, avg_word_len, digit_count, upper_count, punct_count, unique_words]).astype(float)

    def get_feature_names_out(self, input_features=None):
        name = input_features[0] if input_features is not None and len(input_features) > 0 else self.prefix
        return np.array([
            name + '_char_len', name + '_word_count', name + '_avg_word_len',
            name + '_digit_count', name + '_upper_count', name + '_punct_count',
            name + '_unique_words'
        ], dtype=object)

CHOICES = {
    'Impute Median', 'Impute Mean', 'One-Hot Encoding', 'Standard Scaling',
    'Keep Raw', 'Discretize Binning',
    'TF-IDF Vectorization', 'Text Feature Extraction',
    'TF-IDF', 'Text Features',
    'Power Transform',   # Yeo-Johnson: reduces skew, works with negative values
    'Drop Feature',      # leave the column out of the model (empty, constant or identifier-like)
}


CSV_ENCODINGS = ('utf-8-sig', 'cp1252', 'latin-1')


def read_csv_bytes(data, **options):
    """Read CSV bytes as UTF-8 (with or without a BOM), then Windows-1252, then Latin-1.

    Excel on Windows saves "CSV" in the local code page, so a UTF-8-only reader rejects many real
    files. Latin-1 maps every byte, so the last attempt always decodes.
    """
    for encoding in CSV_ENCODINGS:
        try:
            return pd.read_csv(io.BytesIO(data), encoding=encoding, **options)
        except UnicodeDecodeError:
            continue
    raise ValueError('The file is not readable text in UTF-8, Windows-1252 or Latin-1.')


def _power():
    from sklearn.preprocessing import PowerTransformer
    return PowerTransformer(method='yeo-johnson', standardize=True)

def is_text_column(series):
    if pd.api.types.is_numeric_dtype(series):
        return False
    samples = series.dropna().astype(str).head(100)
    if len(samples) == 0:
        return False
    date_shaped = samples.str.match(r'^\d{4}[-/]\d{1,2}[-/]\d{1,2}').all()
    if date_shaped and pd.to_datetime(samples, errors='coerce', format='mixed').notna().all():
        return False
    mean_words = samples.str.split().str.len().mean()
    mean_len = samples.str.len().mean()
    if mean_len >= 80 or mean_words >= 8:
        return True
    if mean_words >= 4 and mean_len >= 30 and (series.nunique() / max(1, len(series.dropna()))) > 0.3:
        return True
    return False

def _to_number():
    from sklearn.preprocessing import FunctionTransformer
    return FunctionTransformer(pd.DataFrame.apply, kw_args={'func': pd.to_numeric, 'errors': 'coerce'}, feature_names_out='one-to-one')


def build_preprocessor(frame, decisions=None, method='Median'):
    decisions = decisions or {}
    transforms = []
    # KNN must see multiple numeric features to find meaningful neighbors.
    knn_columns = [column for column in frame.columns if pd.api.types.is_numeric_dtype(frame[column]) and decisions.get(column) not in {'Impute Mean', 'Impute Median', 'Drop Feature'}] if method == 'KNN' else []
    if knn_columns:
        after_imputation = []
        for index, column in enumerate(knn_columns):
            choice = decisions.get(column, 'Standard Scaling')
            if choice not in CHOICES: raise ValueError(f'Unsupported transformation: {choice}')
            transform = StandardScaler() if choice == 'Standard Scaling' else _power() if choice == 'Power Transform' else KBinsDiscretizer(n_bins=4, encode='ordinal', strategy='quantile') if choice == 'Discretize Binning' else OneHotEncoder(handle_unknown='ignore', sparse_output=False, max_categories=32) if choice == 'One-Hot Encoding' else 'passthrough'
            after_imputation.append((f'column{index}', transform, [index]))
        transforms.append(('numeric_knn', Pipeline([('to_number', _to_number()), ('impute', KNNImputerPreservingNames(n_neighbors=5, keep_empty_features=True)), ('transform', ColumnTransformer(after_imputation, verbose_feature_names_out=False))]), knn_columns))
    for index, column in enumerate(frame.columns):
        if column in knn_columns: continue
        numeric = pd.api.types.is_numeric_dtype(frame[column])
        is_text = not numeric and is_text_column(frame[column])
        default_choice = 'Standard Scaling' if numeric else ('TF-IDF Vectorization' if is_text else 'One-Hot Encoding')
        choice = decisions.get(column, default_choice)
        if choice not in CHOICES:
            raise ValueError(f'Unsupported transformation: {choice}')
        if choice == 'Drop Feature':
            continue
        steps = []
        if choice in {'TF-IDF Vectorization', 'TF-IDF'}:
            steps.append(('tfidf', TextTfidfVectorizer(prefix=column, max_features=32)))
        elif choice in {'Text Feature Extraction', 'Text Features'}:
            steps.append(('extract', TextFeatureExtractor(prefix=column)))
            steps.append(('scale', StandardScaler()))
        elif numeric:
            if method == 'KNN' and choice not in {'Impute Mean', 'Impute Median'}:
                imputer = KNNImputerPreservingNames(n_neighbors=5, keep_empty_features=True)
            else:
                strategy = 'mean' if choice == 'Impute Mean' else 'median' if choice == 'Impute Median' else 'mean' if method == 'Mean' else 'most_frequent' if method == 'Mode' else 'median'
                imputer = SimpleImputer(strategy=strategy, keep_empty_features=True)
            steps.append(('to_number', _to_number()))
            steps.append(('impute', imputer))
            if choice == 'Standard Scaling': steps.append(('scale', StandardScaler()))
            if choice == 'Power Transform': steps.append(('power', _power()))
            if choice == 'Discretize Binning': steps.append(('bin', KBinsDiscretizer(n_bins=4, encode='ordinal', strategy='quantile')))
            if choice == 'One-Hot Encoding': steps.append(('encode', OneHotEncoder(handle_unknown='ignore', sparse_output=False, max_categories=32)))
        else:
            steps.append(('impute', SimpleImputer(strategy='most_frequent', keep_empty_features=True)))
            if choice == 'One-Hot Encoding':
                steps.append(('encode', OneHotEncoder(handle_unknown='ignore', sparse_output=False, max_categories=32)))
            else:
                steps.append(('encode', OrdinalEncoder(handle_unknown='use_encoded_value', unknown_value=-1)))
                if choice == 'Standard Scaling': steps.append(('scale', StandardScaler()))
        transforms.append((f'feature{index}', Pipeline(steps), [column]))
    if not transforms:
        raise ValueError('Every predictor is set to Drop Feature; keep at least one column')
    return ColumnTransformer(transforms, verbose_feature_names_out=False, sparse_threshold=0)

# Placeholders that mean "no value" in exported spreadsheets (compared after stripping spaces, case-insensitive).
MISSING_TOKENS = {'', '?', 'na', 'n/a', 'nan', 'null', 'none', '-', '--'}


def coerce_numeric_text(frame):
    """Convert text columns whose every real value is a number into numeric columns.

    CSV exports often write a missing number as a blank space or "?" (Telco's TotalCharges,
    Auto MPG's horsepower), which makes pandas read the whole column as text. Such a column
    would otherwise be one-hot encoded or dropped as an identifier. Placeholders become NaN,
    so the imputation chosen during training fills them. Columns with any real non-numeric
    value are left alone.
    """
    frame = frame.copy()
    for column in frame.columns:
        series = frame[column]
        if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
            continue
        text = series.astype('string').str.strip()
        text = text.mask(text.str.lower().isin(MISSING_TOKENS))
        present = text.dropna()
        if present.empty:
            continue
        numbers = pd.to_numeric(present, errors='coerce')
        if numbers.notna().all():
            frame[column] = pd.to_numeric(text, errors='coerce').astype(float)
    return frame


def clean_frame(frame):
    frame = coerce_numeric_text(frame.replace([np.inf, -np.inf], np.nan))
    for column in frame.select_dtypes(exclude=np.number):
        frame[column] = frame[column].map(lambda value: str(value) if pd.notna(value) else np.nan)
    return frame

def transformed_preview(frame, target, decisions):
    features = clean_frame(frame.drop(columns=[target]))
    preprocessor = build_preprocessor(features, decisions)
    values = preprocessor.fit_transform(features)
    if hasattr(values, 'toarray'):
        values = values.toarray()
    output = pd.DataFrame(values, columns=preprocessor.get_feature_names_out(), index=frame.index)
    output[target] = frame[target]
    return output
