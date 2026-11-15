import io
import pickle
import unittest
import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression

from services.preprocessing import (
    TextTfidfVectorizer,
    TextFeatureExtractor,
    is_text_column,
    build_preprocessor,
    transformed_preview,
    clean_frame,
    CHOICES
)
from services.dataset import DatasetService
from sandbox.operations import execute, ArtifactSink
from sandbox.training import train


class NlpPreprocessingTests(unittest.TestCase):
    def test_text_tfidf_vectorizer_basic(self):
        vec = TextTfidfVectorizer(prefix='feedback', max_features=10)
        docs = pd.Series([
            'Excellent customer support and speedy delivery!',
            'Terrible experience, arrived broken.',
            None,
            'Fast support, highly recommended product.'
        ])
        vec.fit(docs)
        names = vec.get_feature_names_out(['feedback'])
        self.assertGreater(len(names), 0)
        self.assertTrue(all(name.startswith('feedback_tfidf_') for name in names))

        transformed = vec.transform(docs)
        self.assertEqual(transformed.shape, (4, len(names)))
        self.assertIsInstance(transformed, np.ndarray)
        self.assertTrue(np.all(np.isfinite(transformed)))
        # Row 2 was None, should be all zeros
        self.assertTrue(np.all(transformed[2] == 0))

    def test_text_tfidf_empty_and_nan_resilience(self):
        vec = TextTfidfVectorizer(prefix='empty_col')
        docs = pd.Series([None, '', '   ', np.nan])
        vec.fit(docs)
        names = vec.get_feature_names_out(['empty_col'])
        self.assertEqual(len(names), 1)
        self.assertEqual(names[0], 'empty_col_tfidf_empty')
        transformed = vec.transform(docs)
        self.assertEqual(transformed.shape, (4, 1))
        self.assertTrue(np.all(transformed == 0))

    def test_text_feature_extractor_metrics(self):
        extractor = TextFeatureExtractor(prefix='comment')
        docs = pd.Series([
            'Order #1234 arrived TODAY! Super happy :)',
            'No.',
            None
        ])
        extractor.fit(docs)
        names = extractor.get_feature_names_out(['comment'])
        expected_names = [
            'comment_char_len', 'comment_word_count', 'comment_avg_word_len',
            'comment_digit_count', 'comment_upper_count', 'comment_punct_count',
            'comment_unique_words'
        ]
        self.assertEqual(list(names), expected_names)

        transformed = extractor.transform(docs)
        self.assertEqual(transformed.shape, (3, 7))
        # First row checks: has digits 1,2,3,4 (count 4), uppercase 'TODAY', etc.
        self.assertGreater(transformed[0, 3], 0)  # digit_count
        self.assertGreater(transformed[0, 4], 0)  # upper_count
        self.assertGreater(transformed[0, 5], 0)  # punct_count
        # Row 2: None -> all 0
        self.assertTrue(np.all(transformed[2] == 0))

    def test_pickle_roundtrip_transformers(self):
        vec = TextTfidfVectorizer(prefix='notes', max_features=8)
        docs = pd.Series(['First sentence', 'Second sentence', 'Third test sentence'])
        vec.fit(docs)
        pickled = pickle.dumps(vec)
        unpickled = pickle.loads(pickled)
        np.testing.assert_array_equal(vec.transform(docs), unpickled.transform(docs))

        extractor = TextFeatureExtractor(prefix='notes')
        extractor.fit(docs)
        p_extractor = pickle.loads(pickle.dumps(extractor))
        np.testing.assert_array_equal(extractor.transform(docs), p_extractor.transform(docs))

    def test_is_text_column_detection(self):
        # Numerical
        num_s = pd.Series([1.0, 2.0, 3.0, 4.0])
        self.assertFalse(is_text_column(num_s))

        # Categorical short
        cat_s = pd.Series(['male', 'female', 'male', 'female'] * 10)
        self.assertFalse(is_text_column(cat_s))

        # Date formatted
        date_s = pd.Series(['2026-01-01', '2026-02-01', '2026-03-01'] * 10)
        self.assertFalse(is_text_column(date_s))

        # Unstructured free text
        text_s = pd.Series([
            'This is a customer review stating that the package arrived in great condition.',
            'Another review mentioning that customer service was prompt and solved the billing issue.',
            'Neutral comment about delivery time taking three days instead of two.'
        ] * 10)
        self.assertTrue(is_text_column(text_s))

    def test_build_preprocessor_with_nlp_choices(self):
        df = pd.DataFrame({
            'num': [10.0, 20.0, 30.0, 40.0],
            'cat': ['A', 'B', 'A', 'B'],
            'review_tfidf': [
                'Great quality product with fast shipping',
                'Broken upon delivery, bad experience',
                'Average item, neither good nor bad',
                'Super fast response from customer support'
            ],
            'review_extract': [
                'Text message 1 with #hashtag!',
                'Short note 2',
                'Another longer sentence for extraction 3',
                'Fourth message'
            ]
        })

        decisions = {
            'review_tfidf': 'TF-IDF Vectorization',
            'review_extract': 'Text Feature Extraction'
        }
        preprocessor = build_preprocessor(df, decisions)
        transformed = preprocessor.fit_transform(df)
        self.assertIsInstance(transformed, np.ndarray)
        feature_names = preprocessor.get_feature_names_out()
        self.assertEqual(len(feature_names), transformed.shape[1])

        # Verify feature prefixes
        self.assertTrue(any(f.startswith('review_tfidf_tfidf_') for f in feature_names))
        self.assertTrue(any(f.startswith('review_extract_') for f in feature_names))
        self.assertIn('num', feature_names)

    def test_transformed_preview_and_sandbox_transform(self):
        df = pd.DataFrame({
            'price': [10.0, 25.0, 15.0, 30.0],
            'feedback': [
                'Excellent purchase love it',
                'Disappointed, broke quickly',
                'Pretty good value for money',
                'Customer service was very unhelpful'
            ],
            'target': [1, 0, 1, 0]
        })
        csv_bytes = df.to_csv(index=False).encode('utf-8')

        # Run transform operation for TF-IDF Vectorization
        result, exported = execute(
            'transform',
            {
                'feature': 'feedback',
                'target': 'target',
                'choices': {'feedback': 'TF-IDF Vectorization'}
            },
            {'dataset.csv': csv_bytes}
        )
        self.assertIn('before_corr', result)
        self.assertIn('after_corr', result)
        self.assertIn('better', result)
        self.assertIn('dataset.csv', exported)

        transformed_df = pd.read_csv(io.BytesIO(exported['dataset.csv']))
        self.assertIn('target', transformed_df.columns)
        self.assertTrue(any(col.startswith('feedback_tfidf_') for col in transformed_df.columns))

    def test_sandbox_train_predict_explain_with_nlp(self):
        rng = np.random.default_rng(42)
        n = 30
        classes = ['pos', 'neg']
        targets = rng.choice(classes, size=n)
        reviews = [
            'Outstanding product five stars definitely recommend!' if t == 'pos'
            else 'Worst experience ever terrible customer support refunded'
            for t in targets
        ]
        prices = rng.normal(50, 10, size=n)

        df = pd.DataFrame({
            'review': reviews,
            'price': prices,
            'target': targets
        })
        csv_bytes = df.to_csv(index=False).encode('utf-8')

        sink = ArtifactSink()
        config = {
            'target': 'target',
            'problem_type': 'classification',
            'choices': {'review': 'TF-IDF Vectorization'}
        }

        train_result = train(csv_bytes, config, sink)
        self.assertIn('best_model', train_result)
        self.assertIn('model_selection', train_result)
        self.assertIn('model_path', train_result)

        # Verify champion artifact was saved
        model_name = train_result['model_path']
        self.assertIn(model_name, sink.artifacts)
        model_pkl = sink.artifacts[model_name]

        # Test predict operation with new rows
        test_rows = [
            {'review': 'Outstanding product love it', 'price': 52.0},
            {'review': 'Worst product broke immediately', 'price': 48.0}
        ]
        pred_res, _ = execute('predict', {
            'target': 'target',
            'problem_type': 'classification',
            'rows': test_rows
        }, {'model.pkl': model_pkl})
        self.assertEqual(len(pred_res['predictions']), 2)
        self.assertIn('probabilities', pred_res)

        # Test explain operation
        explain_res, _ = execute('explain', {
            'row_index': 0,
            'target': 'target',
            'problem_type': 'classification'
        }, {'model.pkl': model_pkl, 'dataset.csv': csv_bytes})
        self.assertIn('drivers', explain_res)
        self.assertIn('prediction', explain_res)

        # Test champion operation
        champ_res, _ = execute('champion', {
            'target': 'target',
            'problem_type': 'classification'
        }, {'model.pkl': model_pkl, 'dataset.csv': csv_bytes})
        self.assertIn('shap_global', champ_res)
        self.assertGreater(len(champ_res['top_features']), 0)

    def test_dataset_profiling_nlp_detection(self):
        df = pd.DataFrame({
            'num_col': [1, 2, 3, 4] * 10,
            'cat_col': ['A', 'B'] * 20,
            'text_col': [
                'Detailed customer review feedback describing their purchasing experience in full length.',
                'Another long commentary explaining product delivery packaging and warranty terms.'
            ] * 20,
            'target': ['yes', 'no'] * 20
        })
        profile = DatasetService._profile_dataset(df.to_csv(index=False).encode(), 'target')
        self.assertEqual(profile['text_count'], 1)
        self.assertEqual(profile['categorical_count'], 2)  # cat_col and target
        self.assertEqual(profile['numerical_count'], 1)
        text_feat = next(f for f in profile['features'] if f['name'] == 'text_col')
        self.assertEqual(text_feat['semantic_type'], 'text')


if __name__ == '__main__':
    unittest.main()
