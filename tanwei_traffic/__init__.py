"""Tanwei-owned canonical traffic observation primitives.

This package intentionally has no packet-capture or machine-learning runtime
dependencies. Edge and training code must consume the same schema and views.
"""

from .identity import build_bidirectional_flow_identity
from .schema import (
    FLOW_OBSERVATION_SCHEMA_VERSION,
    FlowHeaderV2,
    FlowObservationV2,
    PacketObservationV2,
    ProtocolFact,
)
from .validation import ObservationValidationError, validate_observation
from .views import (
    LLM_RENDER_VIEW_VERSION,
    SVM_FEATURE_VIEW_VERSION,
    NumericFeatureView,
    render_llm_view,
    render_view_sha256,
    to_svm_feature_view,
)

__all__ = [
    "FLOW_OBSERVATION_SCHEMA_VERSION",
    "LLM_RENDER_VIEW_VERSION",
    "SVM_FEATURE_VIEW_VERSION",
    "FlowHeaderV2",
    "FlowObservationV2",
    "NumericFeatureView",
    "ObservationValidationError",
    "PacketObservationV2",
    "ProtocolFact",
    "build_bidirectional_flow_identity",
    "render_llm_view",
    "render_view_sha256",
    "to_svm_feature_view",
    "validate_observation",
]
