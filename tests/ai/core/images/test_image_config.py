"""Image model configs and request checks (no engine)."""

import pytest

from ai.core.images.image_config import (ImageConfigError, ImageModelConfig, build_job, is_image_config,
                                         parse_size, resolve_file)


def config_dict(**props):
    base = {"files": {"diffusion_model_path": {"repo_id": "a/b", "filename": "m.gguf"}, "vae_path": "/x/ae.sft"},
            "engine_options": {"offload_params_to_cpu": True},
            "defaults": {"width": 1024, "height": 768, "steps": 8, "cfg_scale": 1.0}}
    base.update(props)
    return {"model_name": "zi", "model_type": "sd_cpp", "model_properties": base}


class TestConfig:
    def test_valid_config(self):
        config = ImageModelConfig.from_dict(config_dict(), "images/zi")
        assert config.name == "zi" and config.engine_options == {"offload_params_to_cpu": True}
        assert config.to_worker()["files"]["vae_path"] == "/x/ae.sft"

    def test_is_image_config(self):
        assert is_image_config(config_dict()) and not is_image_config({"model_type": "gguf"})

    def test_llm_config_is_refused(self):
        with pytest.raises(ImageConfigError, match="not an image model"):
            ImageModelConfig.from_dict({"model_type": "gguf"}, "chat")

    @pytest.mark.parametrize("files, message", [
        ({}, "no model_properties.files"),
        ({"vae_path": "/x"}, "needs model_path or diffusion_model_path"),
        ({"diffusion_model_path": "/m", "weird_path": "/x"}, "unknown file keys"),
        ({"diffusion_model_path": {"repo_id": "a/b"}}, "needs repo_id and filename"),
        ({"diffusion_model_path": ""}, "must be a path"),
    ])
    def test_bad_files(self, files, message):
        with pytest.raises(ImageConfigError, match=message):
            ImageModelConfig.from_dict(config_dict(files=files), "k")

    def test_unknown_engine_option(self):
        with pytest.raises(ImageConfigError, match="unknown engine_options"):
            ImageModelConfig.from_dict(config_dict(engine_options={"turbo": True}), "k")


class TestJob:
    config = ImageModelConfig.from_dict(config_dict(), "k")

    def test_defaults_fill_the_request(self):
        job = build_job(self.config, {"prompt": " a fox "})
        assert job == {"prompt": "a fox", "negative_prompt": "", "n": 1, "width": 1024, "height": 768,
                       "steps": 8, "cfg_scale": 1.0, "seed": -1, "vae_tiling": "auto",
                       "vae_tiling_min_free_mb": 7500}

    def test_request_wins_and_size_beats_width(self):
        job = build_job(self.config, {"prompt": "x", "size": "512x640", "width": 2000, "steps": 4, "seed": 7,
                                      "sample_method": "euler", "n": 2})
        assert (job["width"], job["height"], job["steps"], job["seed"], job["n"]) == (512, 640, 4, 7, 2)
        assert job["sample_method"] == "euler"

    def test_sides_round_down_to_16(self):
        assert build_job(self.config, {"prompt": "x", "width": 1000, "height": 1000})["width"] == 992

    @pytest.mark.parametrize("request_, message", [
        ({"prompt": "  "}, "empty"),
        ({"prompt": "x" * 4001}, "longer than"),
        ({"prompt": "x", "size": "big"}, "Invalid size"),
        ({"prompt": "x", "width": 100}, "between 256 and 2048"),
        ({"prompt": "x", "n": 9}, "n must be"),
        ({"prompt": "x", "steps": 0}, "steps must be"),
        ({"prompt": "x", "seed": "abc"}, "Invalid number"),
        ({"prompt": "x", "vae_tiling": "sometimes"}, "vae_tiling must be"),
    ])
    def test_limits(self, request_, message):
        with pytest.raises(ImageConfigError, match=message):
            build_job(self.config, request_)

    @pytest.mark.parametrize("value, expected", [(True, True), ("false", False), ("AUTO", "auto"), (None, "auto")])
    def test_vae_tiling(self, value, expected):
        assert build_job(self.config, {"prompt": "x", "vae_tiling": value})["vae_tiling"] == expected

    def test_parse_size(self):
        assert parse_size("1024X768") == (1024, 768) and parse_size("auto") is None and parse_size(None) is None


class TestResolveFile:
    def test_local_path(self, tmp_path):
        path = tmp_path / "m.gguf"
        path.write_bytes(b"x")
        assert resolve_file(str(path)) == str(path)

    def test_missing_local_path(self, tmp_path):
        with pytest.raises(ImageConfigError, match="not found"):
            resolve_file(str(tmp_path / "nope.gguf"))

    def test_hf_file_is_downloaded(self):
        calls = []
        path = resolve_file({"repo_id": "a/b", "filename": "m.gguf"},
                            download=lambda **kw: calls.append(kw) or "/cache/m.gguf")
        assert path == "/cache/m.gguf" and calls == [{"repo_id": "a/b", "filename": "m.gguf"}]
