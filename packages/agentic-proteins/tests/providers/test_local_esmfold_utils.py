# SPDX-License-Identifier: Apache-2.0
# Copyright © 2025 Bijan Mousavi

from __future__ import annotations

from importlib import import_module
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any

import pytest

from agentic_proteins.providers.errors import PredictionError
from bijux_proteomics_foundation.testing.skip_policy import (
    SkipCategory,
    import_or_skip,
)

torch = import_or_skip(
    "torch",
    category=SkipCategory.OPTIONAL_DEPENDENCY,
    reason="torch is required for the local esmfold utility surface",
)
LocalESMFoldProvider = import_module(
    "agentic_proteins.providers.local.esmfold"
).LocalESMFoldProvider


def test_format_atom_name_alignment() -> None:
    assert LocalESMFoldProvider._format_atom_name("CA", "C") == "  CA"
    assert LocalESMFoldProvider._format_atom_name("ATOM", "CA") == "ATOM"


def test_positions_to_backbone_pdb_smoke() -> None:
    provider = LocalESMFoldProvider.__new__(LocalESMFoldProvider)
    sequence = "AC"
    positions = torch.zeros((2, 4, 3))
    positions[0, 0] = torch.tensor([1.0, 2.0, 3.0])
    positions[1, 1] = torch.tensor([4.0, 5.0, 6.0])
    plddt = torch.tensor([0.5, 0.9])
    pdb = provider._positions_to_backbone_pdb(sequence, positions, plddt)
    assert "ATOM" in pdb
    assert "ENDMDL" in pdb


def test_positions_to_backbone_pdb_uses_atom37_oxygen() -> None:
    provider = LocalESMFoldProvider.__new__(LocalESMFoldProvider)
    positions = torch.zeros((1, 37, 3))
    positions[0, 3] = torch.tensor([3.0, 3.0, 3.0])  # CB
    positions[0, 4] = torch.tensor([4.0, 4.0, 4.0])  # O

    pdb = provider._positions_to_backbone_pdb("A", positions, torch.tensor([0.9]))
    oxygen = next(line for line in pdb.splitlines() if line[12:16].strip() == "O")

    assert tuple(float(oxygen[i : i + 8]) for i in (30, 38, 46)) == (4.0, 4.0, 4.0)


def test_model_loader_uses_published_default_revision(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[tuple[str, str]] = []

    class Tokenizer:
        @classmethod
        def from_pretrained(cls, source: str, **kwargs: Any) -> Any:
            calls.append((source, kwargs["revision"]))
            return object()

    class Model:
        @classmethod
        def from_pretrained(cls, source: str, **kwargs: Any) -> Any:
            calls.append((source, kwargs["revision"]))
            return cls()

        def to(self, _device: str) -> Any:
            return self

    monkeypatch.setitem(
        sys.modules,
        "transformers",
        SimpleNamespace(EsmTokenizer=Tokenizer, EsmForProteinFolding=Model),
    )
    monkeypatch.delenv("ESMFOLD_REVISION", raising=False)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    provider = LocalESMFoldProvider(model_path=str(tmp_path / "absent"))

    provider._load_model()

    assert calls == [
        ("facebook/esmfold_v1", "75a3841ee059df2bf4d56688166c8fb459ddd97a"),
        ("facebook/esmfold_v1", "75a3841ee059df2bf4d56688166c8fb459ddd97a"),
    ]


def test_positions_to_backbone_pdb_invalid_shape() -> None:
    provider = LocalESMFoldProvider.__new__(LocalESMFoldProvider)
    sequence = "AC"
    positions = torch.zeros((1, 4, 3))
    plddt = torch.tensor([0.5, 0.9])
    with pytest.raises(PredictionError, match="Expected positions"):
        provider._positions_to_backbone_pdb(sequence, positions, plddt)


def test_positions_to_backbone_pdb_requires_atoms() -> None:
    provider = LocalESMFoldProvider.__new__(LocalESMFoldProvider)
    sequence = "AC"
    positions = torch.zeros((2, 3, 3))
    plddt = torch.tensor([0.5, 0.9])
    with pytest.raises(PredictionError, match="Need at least 4 atoms"):
        provider._positions_to_backbone_pdb(sequence, positions, plddt)


def test_positions_to_backbone_pdb_skips_nonfinite() -> None:
    provider = LocalESMFoldProvider.__new__(LocalESMFoldProvider)
    sequence = "AC"
    positions = torch.zeros((2, 4, 3))
    positions[0, 0] = torch.tensor([float("nan"), 0.0, 0.0])
    plddt = torch.tensor([0.5, 0.9])
    pdb = provider._positions_to_backbone_pdb(sequence, positions, plddt)
    assert "ENDMDL" in pdb


def test_to_per_res_plddt_normalizes_values() -> None:
    provider = LocalESMFoldProvider.__new__(LocalESMFoldProvider)
    raw = torch.tensor([[50.0, 60.0], [70.0, 80.0]])
    per_res = provider._to_per_res_plddt(raw, n_res=2, n_atoms=2)
    assert per_res.shape[0] == 2
    assert float(per_res.max().item()) <= 1.0


def test_to_per_res_plddt_rejects_bad_shape() -> None:
    provider = LocalESMFoldProvider.__new__(LocalESMFoldProvider)
    raw = torch.zeros((3,))
    with pytest.raises(PredictionError, match="Unexpected 1D pLDDT"):
        provider._to_per_res_plddt(raw, n_res=2, n_atoms=2)


def test_to_per_res_plddt_requires_dims() -> None:
    provider = LocalESMFoldProvider.__new__(LocalESMFoldProvider)
    raw = torch.zeros((2, 2))
    with pytest.raises(TypeError, match="n_res"):
        provider._to_per_res_plddt(raw)


def test_to_per_res_plddt_handles_5d() -> None:
    provider = LocalESMFoldProvider.__new__(LocalESMFoldProvider)
    raw = torch.ones((2, 1, 2, 4, 1))
    per_res = provider._to_per_res_plddt(raw, n_res=2, n_atoms=4)
    assert per_res.shape == (2,)


def test_to_per_res_plddt_handles_3d() -> None:
    provider = LocalESMFoldProvider.__new__(LocalESMFoldProvider)
    raw = torch.ones((2, 4, 1))
    per_res = provider._to_per_res_plddt(raw, n_res=2, n_atoms=4)
    assert per_res.shape == (2,)


def test_predict_empty_sequence(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = LocalESMFoldProvider(model_path="models/esmfold", token=None)
    monkeypatch.setattr(provider, "_check_circuit", lambda: None)
    with pytest.raises(PredictionError, match="Empty sequence"):
        provider.predict("", timeout=1.0)


def test_predict_missing_outputs(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = LocalESMFoldProvider(model_path="models/esmfold", token=None)
    monkeypatch.setattr(provider, "_check_circuit", lambda: None)

    class _Inputs:
        def to(self, _device: str) -> dict[str, Any]:
            return {"input_ids": torch.ones((1, 1))}

    class _Tokenizer:
        def __call__(self, *_args: object, **_kwargs: object) -> _Inputs:
            return _Inputs()

    class _Model:
        def __call__(self, **_kwargs: object) -> object:
            return type("Out", (), {"positions": None, "plddt": None})()

    def _load_model() -> None:
        provider.tokenizer = _Tokenizer()
        provider.model = _Model()

    monkeypatch.setattr(provider, "_load_model", _load_model)
    with pytest.raises(PredictionError, match="missing 'positions'"):
        provider.predict("ACD", timeout=1.0)


def test_predict_success_minimal(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = LocalESMFoldProvider(model_path="models/esmfold", token=None)
    provider.device = "cpu"
    monkeypatch.setattr(provider, "_check_circuit", lambda: None)
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)

    class _Inputs:
        def to(self, _device: str) -> dict[str, Any]:
            return {"input_ids": torch.ones((1, 3))}

    class _Tokenizer:
        def __call__(self, *_args: object, **_kwargs: object) -> _Inputs:
            return _Inputs()

    class _Model:
        def __call__(self, **_kwargs: object) -> object:
            positions = torch.zeros((3, 4, 3))
            plddt = torch.ones((3, 4))
            return type("Out", (), {"positions": positions, "plddt": plddt})()

    def _load_model() -> None:
        provider.tokenizer = _Tokenizer()
        provider.model = _Model()

    monkeypatch.setattr(provider, "_load_model", _load_model)
    result = provider.predict("ACD", timeout=2.0, seed=123)
    assert result.pdb_text
    assert result.raw["sequence_length"] == 3
