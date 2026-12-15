"""UMAPotential: fairchem (adapted from an earlier UMA project), units metal. LAMMPS binding in lammps_binding.py."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any, ClassVar

from .base import Potential


@lru_cache(maxsize=1)
def predictor(model: str, device: str, composition: tuple) -> Any:
    """Below compute capability 7.0 (Pascal) without Triton: no torch.compile, plain PyTorch kernels, Triton overrides of torch off.
    merge_mole fixes the model to one composition, so one predictor per composition (elements, charge, spin), only the last one is kept."""
    from fairchem.core import pretrained_mlip

    settings = {}
    if device.startswith("cuda"):
        import torch

        if torch.cuda.get_device_capability() < (7, 0):
            from fairchem.core.units.mlip_unit.api.inference import InferenceSettings

            try:
                from torch._native import triton_utils
                triton_utils.deregister_op_overrides()
            except ImportError:
                pass
            settings["inference_settings"] = InferenceSettings(tf32=False, activation_checkpointing=False, merge_mole=True,
                                                               compile=False, execution_mode="umas_fast_pytorch")
    return pretrained_mlip.get_predict_unit(model, device=device, **settings)


@dataclass
class UMAPotential(Potential, name="uma"):
    package: ClassVar[str] = "fairchem-core"
    units: ClassVar[str] = "metal"
    local: ClassVar[tuple[str, ...]] = ("device",)                   # from the node, does not change input_hash
    model: str = "uma-s-1p2p1"
    task: str = "omol"
    device: str = "cuda"

