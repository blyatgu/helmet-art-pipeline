"""End-to-end helmet artwork workflow: runnable first-party core + neutral fixtures.

Stages: compose -> atlas/print/seam -> local inpainting -> movable assets/QA ->
workbench -> neutral viewer host -> release packaging/verification/rollback.
The package contains only first-party code; it does not bundle original/private
artwork, proprietary helmet geometry, prompts or third-party model weights.
"""

from .atlas import build_atlas
from .compose import build_masters
from .inpaint import SD15InpaintProvider, load_sd15_pipeline, local_inpaint
from .movable import (
    QualityConstraintError,
    build_movable_assets,
    composite_layers,
    edit_region,
    layer_alpha,
    render_layer_overview,
)
from .release import (
    ReleaseError,
    build_release,
    exercise_release_workflow,
    promote_release,
    rollback_release,
    self_check,
    verify_archive,
)
from .seam import BAND_MM, blend_pair, seam_weight
from .viewer import build_viewer
from .workbench import build_workbench

__all__ = [
    "BAND_MM",
    "QualityConstraintError",
    "ReleaseError",
    "SD15InpaintProvider",
    "build_atlas",
    "build_masters",
    "build_release",
    "blend_pair",
    "build_movable_assets",
    "build_viewer",
    "build_workbench",
    "composite_layers",
    "edit_region",
    "exercise_release_workflow",
    "layer_alpha",
    "local_inpaint",
    "load_sd15_pipeline",
    "promote_release",
    "render_layer_overview",
    "rollback_release",
    "seam_weight",
    "self_check",
    "verify_archive",
]

__version__ = "1.1.0"
