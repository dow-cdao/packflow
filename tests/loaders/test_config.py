from pathlib import Path

import os

import pytest
import yaml
from packflow.loaders.config import (
    PackflowConfig,
    apply_env_vars,
    load_packflow_config,
    validate_for_export,
)


def test_archive_file_name():
    """Test generating archive file name from config"""
    config = PackflowConfig(name="test_project", version="1.2.3", description="Test")

    result = config.archive_file_name("/tmp/test")

    # Use resolve() since the method resolves paths
    assert result == Path("/tmp/test/test_project-1.2.3.zip").resolve()


def test_archive_file_name_normalizes_hyphens():
    """Test that hyphens are replaced with underscores in archive filename (PEP 625)"""
    config = PackflowConfig(name="test-project", version="1.0.0", description="Test")

    result = config.archive_file_name("/tmp/test")

    # Hyphens normalized to underscores so '-' unambiguously separates name from version
    assert result == Path("/tmp/test/test_project-1.0.0.zip").resolve()


def test_write_yaml(tmp_path):
    """Test writing packflow.yaml with proper structure"""
    config = PackflowConfig(
        name="test_project",
        version="0.1.0",
        description="A test project",
        maintainers=["alice@example.com", "bob@example.com"],
        inference_backend="inference:Backend",
        loader="local",
        python_version="3.10.0",
    )

    yaml_path = config.write_yaml(tmp_path)

    assert yaml_path.exists()
    assert yaml_path.name == "packflow.yaml"

    # Read and verify content
    with yaml_path.open("r") as f:
        content = f.read()

    # Check sections are present
    assert "# === METADATA ===" in content
    assert "# === RUNTIME ===" in content

    # Verify data is correct
    data = yaml.safe_load(content)
    assert data["name"] == "test_project"
    assert data["version"] == "0.1.0"
    assert data["description"] == "A test project"
    assert data["maintainers"] == ["alice@example.com", "bob@example.com"]
    assert data["inference_backend"] == "inference:Backend"
    assert data["loader"] == "local"
    assert data["python_version"] == "3.10.0"


def test_write_yaml_with_custom_fields(tmp_path):
    """Test writing packflow.yaml with extra custom fields nested under 'extra:'"""
    config = PackflowConfig(
        name="test_project",
        version="0.1.0",
        description="Test",
        extra={"custom_field": "custom_value", "another_custom": "another_value"},
    )

    yaml_path = config.write_yaml(tmp_path)

    with yaml_path.open("r") as f:
        content = f.read()

    assert "# === CUSTOM ===" in content

    data = yaml.safe_load(content)
    assert data["extra"]["custom_field"] == "custom_value"
    assert data["extra"]["another_custom"] == "another_value"


def test_write_yaml_with_env_section(tmp_path):
    """Test that env vars are written under # === ENVIRONMENT === section"""
    config = PackflowConfig(
        name="test_project",
        version="0.1.0",
        description="Test",
        env={"MY_VAR": "hello", "OTHER_VAR": "world"},
    )

    yaml_path = config.write_yaml(tmp_path)
    content = yaml_path.read_text()

    assert "# === ENVIRONMENT ===" in content

    data = yaml.safe_load(content)
    assert data["env"]["MY_VAR"] == "hello"
    assert data["env"]["OTHER_VAR"] == "world"


def test_write_yaml_no_env_section_when_empty(tmp_path):
    """Test that no environment section is written when env is empty"""
    config = PackflowConfig(name="test_project", version="0.1.0", description="Test")

    yaml_path = config.write_yaml(tmp_path)
    content = yaml_path.read_text()

    assert "# === ENVIRONMENT ===" not in content


def test_apply_env_vars_sets_values(tmp_path):
    """Test that apply_env_vars sets environment variables"""
    config = PackflowConfig(
        name="test_project", env={"PACKFLOW_TEST_VAR": "test_value"}
    )
    os.environ.pop("PACKFLOW_TEST_VAR", None)

    apply_env_vars(config)

    assert os.environ["PACKFLOW_TEST_VAR"] == "test_value"
    os.environ.pop("PACKFLOW_TEST_VAR", None)


def test_apply_env_vars_no_warning_when_same_value(tmp_path, caplog):
    """Test that no warning is issued when existing value matches"""
    os.environ["PACKFLOW_TEST_VAR"] = "same"
    config = PackflowConfig(name="test_project", env={"PACKFLOW_TEST_VAR": "same"})

    apply_env_vars(config)

    assert os.environ["PACKFLOW_TEST_VAR"] == "same"
    assert "PACKFLOW_TEST_VAR" not in caplog.text
    os.environ.pop("PACKFLOW_TEST_VAR", None)


def test_apply_env_vars_preserves_existing_value(caplog):
    """Test that existing environment variables take precedence over packflow.yaml defaults"""
    os.environ["PACKFLOW_TEST_VAR"] = "original"
    config = PackflowConfig(name="test_project", env={"PACKFLOW_TEST_VAR": "new_value"})

    import logging

    with caplog.at_level(logging.DEBUG):
        apply_env_vars(config)

    assert os.environ["PACKFLOW_TEST_VAR"] == "original"
    os.environ.pop("PACKFLOW_TEST_VAR", None)


def test_write_yaml_no_custom_section_when_extra_empty(tmp_path):
    """Test that no custom section is written when extra is empty"""
    config = PackflowConfig(name="test_project", version="0.1.0", description="Test")

    yaml_path = config.write_yaml(tmp_path)
    content = yaml_path.read_text()

    assert "# === CUSTOM ===" not in content


def test_packflow_config_rejects_unknown_top_level_keys():
    """Test that arbitrary top-level keys are rejected; use extra: instead"""
    with pytest.raises(Exception):  # Pydantic ValidationError
        PackflowConfig(name="test", version="0.1.0", unknown_key="value")


def test_write_requirements(tmp_path):
    """Test writing requirements.txt with packflow version"""
    config = PackflowConfig(name="test_project", version="0.1.0", description="Test")

    req_path = config.write_requirements(tmp_path)

    assert req_path.exists()
    assert req_path.name == "requirements.txt"

    content = req_path.read_text()
    assert content.startswith("packflow==")
    # Version should be present (exact version depends on package)
    assert "." in content  # Should have version number


def test_from_project_path_file_not_found(tmp_path):
    """Test loading config from directory without packflow.yaml raises error"""
    # Empty directory - no packflow.yaml should raise clear error
    with pytest.raises(FileNotFoundError) as exc_info:
        PackflowConfig.from_project_path(tmp_path)

    assert "Not a packflow project" in str(exc_info.value)


def test_load_packflow_config_success(tmp_path):
    """Test load_packflow_config function with valid project"""
    # Create a packflow.yaml
    config_file = tmp_path / "packflow.yaml"
    config_file.write_text(
        """
name: my_project
version: 1.0.0
description: Test project

inference_backend: inference:Backend
loader: local
python_version: 3.10.0
"""
    )

    config = load_packflow_config(str(tmp_path))

    assert isinstance(config, PackflowConfig)
    assert config.name == "my_project"
    assert config.version == "1.0.0"
    assert config.description == "Test project"


def test_load_packflow_config_not_found():
    """Test load_packflow_config with non-existent path"""
    with pytest.raises(NotADirectoryError) as exc_info:
        load_packflow_config("/nonexistent/path/to/project")

    assert "Could not identify packflow project" in str(exc_info.value)


def test_packflow_config_name_allows_hyphens():
    """Test that hyphenated names are accepted (distribution-style naming)"""
    config = PackflowConfig(name="my-test-project", version="0.1.0", description="Test")

    assert config.name == "my-test-project"


def test_packflow_config_name_allows_digits():
    """Test that names with digits are accepted"""
    config = PackflowConfig(name="model_v2", version="0.1.0", description="Test")
    assert config.name == "model_v2"


def test_packflow_config_name_rejects_leading_digit():
    """Test that leading digits are rejected"""
    with pytest.raises(Exception):  # Pydantic ValidationError
        PackflowConfig(name="2cool", version="0.1.0", description="Test")


def test_packflow_config_name_rejects_leading_hyphen():
    """Test that names starting with a hyphen are rejected"""
    with pytest.raises(Exception):  # Pydantic ValidationError
        PackflowConfig(name="-cool-model", version="0.1.0", description="Test")


def test_packflow_config_inference_backend_validation():
    """Test that inference_backend must have colon format"""
    with pytest.raises(Exception):  # Pydantic ValidationError
        PackflowConfig(
            name="test",
            version="0.1.0",
            description="Test",
            inference_backend="invalid_no_colon",
        )


def test_validate_for_export_all_populated():
    """Test that a fully populated config passes validation"""
    config = PackflowConfig(
        name="my-analytic",
        version="1.0.0",
        description="A real analytic",
        maintainers=["alice@example.com"],
        inference_backend="custom_module:MyBackend",
    )
    errors, warnings = validate_for_export(config)
    assert errors == []
    assert warnings == []


def test_validate_for_export_empty_version():
    """Test that empty version is an error"""
    config = PackflowConfig(name="my-analytic", version="")
    errors, warnings = validate_for_export(config)
    assert any("version" in e for e in errors)


def test_validate_for_export_default_inference_backend():
    """Test that the default inference_backend is accepted without warnings"""
    config = PackflowConfig(
        name="my-analytic",
        version="1.0.0",
        inference_backend="inference:Backend",
    )
    errors, warnings = validate_for_export(config)
    assert errors == []
    assert not any("inference_backend" in w for w in warnings)


def test_validate_for_export_empty_description_and_maintainers():
    """Test that empty description and maintainers trigger warnings"""
    config = PackflowConfig(
        name="my-analytic",
        version="1.0.0",
        inference_backend="custom:Backend",
    )
    errors, warnings = validate_for_export(config)
    assert errors == []
    assert any("description" in w for w in warnings)
    assert any("maintainers" in w for w in warnings)
