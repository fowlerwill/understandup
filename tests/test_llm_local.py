"""Tests for the local LLM module."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from understandup.llm_local import (
    DEFAULT_FILENAME,
    DEFAULT_REPO_ID,
    download_model,
    get_model_dir,
    get_model_path,
    is_model_downloaded,
    load_model,
    local_completion,
    unload_model,
)


class TestModelPaths:
    """Tests for model path resolution."""

    def test_model_dir_is_in_home(self) -> None:
        model_dir = get_model_dir()
        assert str(model_dir).startswith(str(Path.home()))
        assert ".understandup" in str(model_dir)
        assert "models" in str(model_dir)

    def test_model_path_includes_filename(self) -> None:
        model_path = get_model_path()
        assert model_path.name == DEFAULT_FILENAME
        assert model_path.parent == get_model_dir()

    def test_is_model_downloaded_false_when_missing(self, tmp_path: Path) -> None:
        with patch("understandup.llm_local.DEFAULT_MODEL_DIR", tmp_path):
            assert not is_model_downloaded()

    def test_is_model_downloaded_true_when_exists(self, tmp_path: Path) -> None:
        model_file = tmp_path / DEFAULT_FILENAME
        model_file.write_text("fake model data")
        with patch("understandup.llm_local.DEFAULT_MODEL_DIR", tmp_path):
            assert is_model_downloaded()


class TestDownloadModel:
    """Tests for model download logic."""

    def test_download_calls_hf_hub(self, tmp_path: Path) -> None:
        """Verify download_model calls hf_hub_download with correct args."""
        with (
            patch("understandup.llm_local.DEFAULT_MODEL_DIR", tmp_path),
            patch("understandup.llm_local.hf_hub_download") as mock_download,
        ):
            expected_path = tmp_path / DEFAULT_FILENAME
            mock_download.return_value = str(expected_path)

            result = download_model()

            mock_download.assert_called_once_with(
                repo_id=DEFAULT_REPO_ID,
                filename=DEFAULT_FILENAME,
                local_dir=str(tmp_path),
            )
            assert result == expected_path

    def test_download_skips_if_already_exists(self, tmp_path: Path) -> None:
        """If the model file already exists, don't re-download."""
        model_file = tmp_path / DEFAULT_FILENAME
        model_file.write_text("fake model data")

        with (
            patch("understandup.llm_local.DEFAULT_MODEL_DIR", tmp_path),
            patch("understandup.llm_local.hf_hub_download") as mock_download,
        ):
            result = download_model()

            mock_download.assert_not_called()
            assert result == model_file

    def test_download_creates_model_dir(self, tmp_path: Path) -> None:
        """The model directory should be created if it doesn't exist."""
        model_dir = tmp_path / "nested" / "models"

        with (
            patch("understandup.llm_local.DEFAULT_MODEL_DIR", model_dir),
            patch("understandup.llm_local.hf_hub_download") as mock_download,
        ):
            mock_download.return_value = str(model_dir / DEFAULT_FILENAME)
            download_model()

            assert model_dir.exists()


class TestLoadModel:
    """Tests for model loading."""

    def setup_method(self) -> None:
        """Reset the singleton before each test."""
        unload_model()

    def test_load_raises_if_model_missing(self, tmp_path: Path) -> None:
        """Should raise FileNotFoundError if model file doesn't exist."""
        missing_path = tmp_path / "nonexistent.gguf"
        with pytest.raises(FileNotFoundError, match="Model not found"):
            load_model(model_path=missing_path)

    def test_load_calls_llama_with_correct_path(self, tmp_path: Path) -> None:
        """Should instantiate Llama with the correct model path."""
        model_file = tmp_path / "test.gguf"
        model_file.write_text("fake")

        mock_llama_cls = MagicMock()
        with patch("llama_cpp.Llama", mock_llama_cls):
            result = load_model(model_path=model_file)
            mock_llama_cls.assert_called_once()
            call_kwargs = mock_llama_cls.call_args
            assert call_kwargs.kwargs["model_path"] == str(model_file)
            assert result == mock_llama_cls.return_value

    def test_unload_clears_singleton(self, tmp_path: Path) -> None:
        """unload_model should clear the cached instance."""
        model_file = tmp_path / "test.gguf"
        model_file.write_text("fake")

        with patch("llama_cpp.Llama"):
            load_model(model_path=model_file)
            unload_model()

            # Loading again should create a new instance
            load_model(model_path=model_file)


class TestLocalCompletion:
    """Tests for the local_completion function."""

    def setup_method(self) -> None:
        unload_model()

    def test_completion_returns_content(self, tmp_path: Path) -> None:
        """Should extract the response content from the LLM output."""
        model_file = tmp_path / "test.gguf"
        model_file.write_text("fake")

        mock_llama = MagicMock()
        mock_llama.create_chat_completion.return_value = {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "This PR fixes authentication bugs.",
                    }
                }
            ]
        }

        with patch("llama_cpp.Llama", return_value=mock_llama):
            load_model(model_path=model_file)
            result = local_completion(messages=[{"role": "user", "content": "Summarize this PR"}])

        assert result == "This PR fixes authentication bugs."

    def test_completion_returns_empty_on_no_choices(self, tmp_path: Path) -> None:
        """Should return empty string if no choices in response."""
        model_file = tmp_path / "test.gguf"
        model_file.write_text("fake")

        mock_llama = MagicMock()
        mock_llama.create_chat_completion.return_value = {"choices": []}

        with patch("llama_cpp.Llama", return_value=mock_llama):
            load_model(model_path=model_file)
            result = local_completion(messages=[{"role": "user", "content": "test"}])

        assert result == ""
