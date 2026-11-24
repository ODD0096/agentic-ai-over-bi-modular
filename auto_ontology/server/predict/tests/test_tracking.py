"""MLflow tracking: workspace names and experiment names (no server needed)."""

from auto_ontology.server.predict import tracking


def test_workspace_name_is_mlflow_safe():
    assert tracking.workspace("demo_mena_energy_001") == "demo-mena-energy-001"
    assert tracking.workspace("Sahra_Gulf__Bank") == "sahra-gulf-bank"


def test_spec_of_reads_both_naming_schemes():
    assert tracking.spec_of("spec-12-Site power forecast") == 12
    assert tracking.spec_of("sahra_gulf_bank/spec-3-ECL") == 3
    assert tracking.spec_of("Default") is None


def test_experiment_name_has_no_prefix_in_a_workspace(monkeypatch):
    spec = {"id": 7, "name": "Produced water"}
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "http://mlflow:5000/mlflow")
    assert tracking.experiment_name("t1", spec) == "spec-7-Produced water"
    monkeypatch.delenv("MLFLOW_TRACKING_URI")
    assert tracking.experiment_name("t1", spec) == "t1/spec-7-Produced water"
