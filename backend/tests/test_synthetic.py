"""Unit and integration tests for synthetic data generation and augmentation."""
import io
import unittest
import numpy as np
import pandas as pd
from unittest.mock import MagicMock, patch

from services.synthetic import (
    GaussianCopulaSynthesizer,
    SMOTESynthesizer,
    generate_synthetic,
    augment_dataset,
    compute_distribution_summary,
)
from sandbox.operations import execute


class SyntheticServiceTests(unittest.TestCase):
    def setUp(self):
        np.random.seed(42)
        n = 200
        age = np.random.randint(20, 65, size=n)
        salary = 30000 + age * 1200 + np.random.normal(0, 5000, size=n)
        dept = np.random.choice(["Eng", "Sales", "HR"], size=n, p=[0.5, 0.3, 0.2])
        # Imbalanced target (10% minority)
        churn = np.where(np.random.rand(n) < 0.15, 1, 0)

        self.df = pd.DataFrame({
            "age": age,
            "salary": salary,
            "dept": dept,
            "churn": churn,
        })

    def test_gaussian_copula_tabular_sampling(self):
        synth = GaussianCopulaSynthesizer(random_state=42)
        synth.fit(self.df)
        samples = synth.sample(n_samples=150)

        self.assertEqual(len(samples), 150)
        self.assertListEqual(list(samples.columns), list(self.df.columns))

        # Check marginal min/max bounds
        self.assertGreaterEqual(samples["age"].min(), self.df["age"].min())
        self.assertLessEqual(samples["age"].max(), self.df["age"].max())
        self.assertGreaterEqual(samples["salary"].min(), self.df["salary"].min())
        self.assertLessEqual(samples["salary"].max(), self.df["salary"].max())

        # Check means are close (within 10% of range)
        age_range = self.df["age"].max() - self.df["age"].min()
        self.assertAlmostEqual(samples["age"].mean(), self.df["age"].mean(), delta=0.15 * age_range)

        # Check categorical proportions
        orig_props = self.df["dept"].value_counts(normalize=True)
        synth_props = samples["dept"].value_counts(normalize=True)
        for cat in ["Eng", "Sales", "HR"]:
            self.assertIn(cat, synth_props)
            self.assertAlmostEqual(orig_props[cat], synth_props[cat], delta=0.15)

    def test_gaussian_copula_handles_edge_cases(self):
        edge_df = pd.DataFrame({
            "constant_num": [42.0] * 20,
            "constant_cat": ["A"] * 20,
            "binary": [0, 1] * 10,
        })
        synth = GaussianCopulaSynthesizer(random_state=42)
        synth.fit(edge_df)
        samples = synth.sample(30)
        self.assertEqual(len(samples), 30)
        self.assertTrue((samples["constant_num"] == 42.0).all())
        self.assertTrue((samples["constant_cat"] == "A").all())

    def test_smote_minority_oversampling_balance(self):
        synth = SMOTESynthesizer(k_neighbors=3, random_state=42)
        synth.fit(self.df, target_col="churn")
        
        orig_counts = self.df["churn"].value_counts()
        majority_count = orig_counts[0]
        minority_count = orig_counts[1]
        expected_to_generate = majority_count - minority_count

        synthetic_samples = synth.sample()
        self.assertEqual(len(synthetic_samples), expected_to_generate)
        self.assertTrue((synthetic_samples["churn"] == 1).all())

        # Combined check
        augmented = augment_dataset(self.df, synthetic_samples)
        self.assertEqual(len(augmented), 2 * majority_count)
        self.assertEqual(augmented["churn"].value_counts()[0], augmented["churn"].value_counts()[1])

    def test_smote_explicit_sample_count(self):
        synth = SMOTESynthesizer(k_neighbors=3, random_state=42)
        synth.fit(self.df, target_col="churn")
        synthetic_samples = synth.sample(n_samples=25)
        self.assertEqual(len(synthetic_samples), 25)
        self.assertTrue((synthetic_samples["churn"] == 1).all())

    def test_smote_multiclass_imbalanced(self):
        multiclass_df = pd.DataFrame({
            "x1": np.random.randn(100),
            "x2": np.random.randn(100),
            "label": ["A"] * 70 + ["B"] * 20 + ["C"] * 10,
        })
        synth = SMOTESynthesizer(k_neighbors=2, random_state=42)
        synth.fit(multiclass_df, target_col="label")
        synthetic = synth.sample()
        # B needs 50, C needs 60
        self.assertEqual(len(synthetic), 50 + 60)
        aug = augment_dataset(multiclass_df, synthetic)
        counts = aug["label"].value_counts()
        self.assertEqual(counts["A"], 70)
        self.assertEqual(counts["B"], 70)
        self.assertEqual(counts["C"], 70)

    def test_generate_synthetic_wrapper_distribution(self):
        synth_df, summary = generate_synthetic(self.df, method="distribution", n_samples=50)
        self.assertEqual(len(synth_df), 50)
        self.assertEqual(summary["original_rows"], len(self.df))
        self.assertEqual(summary["synthetic_rows"], 50)
        self.assertEqual(summary["augmented_rows"], len(self.df) + 50)
        self.assertIn("numerical_metrics", summary)
        self.assertIn("categorical_metrics", summary)

    def test_generate_synthetic_wrapper_smote(self):
        synth_df, summary = generate_synthetic(self.df, method="smote", target_col="churn", n_samples=30)
        self.assertEqual(len(synth_df), 30)
        self.assertIn("class_balance", summary)
        balance = summary["class_balance"]
        self.assertEqual(balance["target"], "churn")
        self.assertIn("orig_counts", balance)
        self.assertIn("synth_counts", balance)

    def test_invalid_methods_and_empty_dataset(self):
        with self.assertRaises(ValueError):
            generate_synthetic(pd.DataFrame(), method="distribution")
        with self.assertRaises(ValueError):
            generate_synthetic(self.df, method="unknown_method")


class SandboxSyntheticOperationTests(unittest.TestCase):
    def setUp(self):
        self.df = pd.DataFrame({
            "age": [25, 30, 45, 50, 35, 60, 28, 42],
            "score": [10.5, 20.0, 15.5, 30.0, 25.0, 40.0, 18.0, 32.0],
            "city": ["NY", "LA", "NY", "SF", "LA", "NY", "SF", "LA"],
            "target": [0, 0, 0, 0, 0, 0, 1, 1],
        })
        self.csv_bytes = self.df.to_csv(index=False).encode("utf-8")

    def test_sandbox_distribution_operation(self):
        payload = {"method": "distribution", "n_samples": 20}
        files = {"dataset.csv": self.csv_bytes}
        result, artifacts = execute("generate_synthetic", payload, files)

        self.assertIn("synthetic.csv", artifacts)
        self.assertEqual(result["synthetic_count"], 20)
        self.assertEqual(len(result["preview_rows"]), 20)
        self.assertListEqual(result["columns"], list(self.df.columns))
        self.assertIn("summary", result)

        synth_df = pd.read_csv(io.BytesIO(artifacts["synthetic.csv"]))
        self.assertEqual(len(synth_df), 20)

    def test_sandbox_smote_operation(self):
        payload = {"method": "smote", "n_samples": 6, "target": "target"}
        files = {"dataset.csv": self.csv_bytes}
        result, artifacts = execute("generate_synthetic", payload, files)

        self.assertIn("synthetic.csv", artifacts)
        self.assertEqual(result["synthetic_count"], 6)
        synth_df = pd.read_csv(io.BytesIO(artifacts["synthetic.csv"]))
        self.assertEqual(len(synth_df), 6)
        self.assertTrue((synth_df["target"] == 1).all())


class RouterSyntheticEndpointsTests(unittest.TestCase):
    def test_router_endpoints_mocked(self):
        from fastapi.testclient import TestClient
        from main import app
        from database.models import User, Project, TrainingJob
        from services.security import get_current_user
        from database.connection import get_db

        df = pd.DataFrame({
            "feature1": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0],
            "feature2": ["A", "B", "A", "B", "A", "B", "A", "B"],
            "target": [0, 0, 0, 0, 0, 0, 1, 1],
        })
        csv_bytes = df.to_csv(index=False).encode("utf-8")

        mock_user = User(id="user-1", username="synthuser", email="synth@test.com")
        mock_project = Project(
            id="proj-123",
            name="Test Synthetic Project",
            username="synthuser",
            dataset_path="s3://test-bucket/datasets/proj-123_data.csv",
            target_variable="target",
            problem_type="classification",
        )

        mock_db = MagicMock()
        def query_side_effect(model):
            q = MagicMock()
            q.filter.return_value = q
            q.filter_by.return_value = q
            if model == Project:
                q.first.return_value = mock_project
            elif model == TrainingJob:
                q.first.return_value = None
            else:
                q.first.return_value = None
            return q
        mock_db.query.side_effect = query_side_effect

        with patch("routers.projects.storage") as mock_storage, \
             patch("routers.projects.run_operation") as mock_run_op:

            mock_storage.download_file.return_value = csv_bytes
            mock_storage.upload_dataset.return_value = "s3://test-bucket/datasets/proj-123_synthetic.csv"
            mock_storage.generate_presigned_download_url.return_value = "https://signed.url/synth.csv"
            mock_storage.client_enabled = True
            mock_storage.bucket_name = "test-bucket"

            mock_run_op.return_value = (
                {
                    "synthetic_count": 10,
                    "preview_rows": df.head(5).to_dict(orient="records"),
                    "columns": list(df.columns),
                    "summary": {"original_rows": 8, "synthetic_rows": 10},
                },
                {"synthetic.csv": csv_bytes},
                {},
            )

            app.dependency_overrides[get_current_user] = lambda: mock_user
            app.dependency_overrides[get_db] = lambda: mock_db
            client = TestClient(app)

            try:
                # 1. Test generate endpoint
                gen_res = client.post(
                    "/api/projects/proj-123/synthetic/generate",
                    json={"method": "distribution", "n_samples": 10},
                )
                self.assertEqual(gen_res.status_code, 200, gen_res.text)
                gen_data = gen_res.json()
                self.assertEqual(gen_data["status"], "success")
                self.assertEqual(gen_data["synthetic_count"], 10)
                self.assertIn("preview_rows", gen_data)
                self.assertEqual(gen_data["download_url"], "https://signed.url/synth.csv")

                # 2. Test download endpoint
                dl_res = client.get("/api/projects/proj-123/synthetic/download")
                self.assertEqual(dl_res.status_code, 200)
                self.assertIn("text/csv", dl_res.headers.get("content-type", ""))

                # 3. Test augment endpoint
                aug_res = client.post(
                    "/api/projects/proj-123/synthetic/augment",
                    json={"method": "distribution", "n_samples": 10},
                )
                self.assertEqual(aug_res.status_code, 200, aug_res.text)
                aug_data = aug_res.json()
                self.assertEqual(aug_data["status"], "success")
                self.assertEqual(aug_data["augmented_count"], len(df))
                self.assertEqual(aug_data["total_rows"], 2 * len(df))

            finally:
                app.dependency_overrides.clear()


if __name__ == "__main__":
    unittest.main()
