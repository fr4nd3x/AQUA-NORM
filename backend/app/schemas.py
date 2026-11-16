from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ------------------------- Autenticación -------------------------
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=3, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)



class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=3, max_length=120)
    email: EmailStr


class UserOut(ORMModel):
    id: int
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ------------------------- Parámetros -------------------------
class ParameterOut(ORMModel):
    id: int
    canonical_name: str
    parameter_key: str
    category: str
    default_unit: str | None = None
    aliases: list[str] = []
    description: str | None = None


class ParameterCreate(BaseModel):
    canonical_name: str = Field(min_length=2, max_length=255)
    category: str = Field(default="General", max_length=120)
    default_unit: str | None = Field(default=None, max_length=80)
    aliases: list[str] = Field(default_factory=list)
    description: str | None = None


class ParameterUpdate(BaseModel):
    canonical_name: str | None = Field(default=None, min_length=2, max_length=255)
    category: str | None = Field(default=None, max_length=120)
    default_unit: str | None = Field(default=None, max_length=80)
    aliases: list[str] | None = None
    description: str | None = None


# ------------------------- Informes de laboratorio -------------------------
class ReportResultInput(BaseModel):
    raw_parameter: str = Field(min_length=1, max_length=500)
    parameter_name: str | None = Field(default=None, max_length=255)
    value_text: str | None = Field(default=None, max_length=120)
    value_numeric: float | None = None
    qualifier: str | None = Field(default=None, max_length=20)
    unit: str | None = Field(default=None, max_length=80)
    basis: str | None = Field(default=None, max_length=30)
    method: str | None = Field(default=None, max_length=255)
    raw_value: str | None = Field(default=None, max_length=255)
    page: int | None = None
    review_required: bool = False
    notes: str | None = None

    @field_validator("value_text", "unit", "method", "qualifier", "basis", mode="before")
    @classmethod
    def empty_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class ReportResultOut(ORMModel):
    id: int
    raw_parameter: str
    parameter_name: str
    parameter_key: str
    value_text: str | None = None
    value_numeric: float | None = None
    qualifier: str | None = None
    unit: str | None = None
    basis: str | None = None
    method: str | None = None
    raw_value: str | None = None
    page: int | None = None
    row_order: int
    review_required: bool
    notes: str | None = None


class ReportCreate(BaseModel):
    sample_code: str = Field(min_length=1, max_length=160)
    report_name: str = Field(min_length=1, max_length=255)
    laboratory: str | None = Field(default=None, max_length=255)
    sample_date: date | None = None
    received_date: date | None = None
    notes: str | None = None
    source_filename: str | None = None
    file_token: str | None = None
    file_type: str = "manual"
    results: list[ReportResultInput] = Field(default_factory=list)


class ReportUpdate(BaseModel):
    sample_code: str | None = Field(default=None, max_length=160)
    report_name: str | None = Field(default=None, max_length=255)
    laboratory: str | None = Field(default=None, max_length=255)
    sample_date: date | None = None
    received_date: date | None = None
    notes: str | None = None
    results: list[ReportResultInput] | None = None


class ReportSummary(ORMModel):
    id: int
    sample_code: str
    report_name: str
    laboratory: str | None = None
    sample_date: date | None = None
    received_date: date | None = None
    source_file: str | None = None
    file_type: str
    status: str
    notes: str | None = None
    created_at: datetime
    results_count: int = 0
    analyses_count: int = 0


class ReportOut(ReportSummary):
    results: list[ReportResultOut] = []
    metadata_json: dict[str, Any] = {}


class ParseResponse(BaseModel):
    file_token: str
    filename: str
    file_type: str
    sample_code: str | None = None
    report_name: str | None = None
    laboratory: str | None = None
    sample_date: date | None = None
    results: list[ReportResultInput]
    warnings: list[str] = []
    needs_review: bool = False
    detected_text_preview: str | None = None


# ------------------------- Normativa -------------------------
class NormLimitOut(ORMModel):
    id: int
    normative_id: int
    subcategory_id: int | None = None
    parameter_key: str
    parameter_name: str
    parameter_type: str
    operator: str
    limit_min: float | None = None
    limit_max: float | None = None
    unit: str | None = None
    basis: str | None = None
    value_text: str | None = None
    condition: str | None = None
    annex: str | None = None
    notes: str | None = None
    special_rule: str | None = None
    is_active: bool


class NormLimitCreate(BaseModel):
    # La normativa se toma de la ruta /normatives/{normative_id}/limits.
    # Se mantiene el campo opcional por compatibilidad con clientes antiguos.
    normative_id: int | None = None
    subcategory_id: int | None = None
    parameter_name: str = Field(min_length=1, max_length=255)
    parameter_type: str = "General"
    operator: Literal["lte", "lt", "gte", "gt", "range", "eq", "absence", "presence", "variation", "special"]
    limit_min: float | None = None
    limit_max: float | None = None
    unit: str | None = None
    basis: str | None = None
    value_text: str | None = None
    condition: str | None = None
    annex: str | None = None
    notes: str | None = None
    special_rule: str | None = None


class NormLimitUpdate(BaseModel):
    parameter_name: str | None = None
    parameter_type: str | None = None
    operator: str | None = None
    limit_min: float | None = None
    limit_max: float | None = None
    unit: str | None = None
    basis: str | None = None
    value_text: str | None = None
    condition: str | None = None
    annex: str | None = None
    notes: str | None = None
    special_rule: str | None = None
    is_active: bool | None = None


class SubcategoryOut(ORMModel):
    id: int
    code: str
    name: str
    description: str | None = None
    limits_count: int = 0


class CategoryOut(ORMModel):
    id: int
    code: str
    name: str
    description: str | None = None
    subcategories: list[SubcategoryOut] = []


class NormativeOut(ORMModel):
    id: int
    code: str
    name: str
    short_name: str
    authority: str
    version: str
    scope: str
    source_url: str | None = None
    notes: str | None = None
    is_active: bool
    categories: list[CategoryOut] = []
    limits_count: int = 0


class CategoryCreate(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=2, max_length=255)
    description: str | None = None


class CategoryUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=40)
    name: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = None


class SubcategoryCreate(BaseModel):
    category_id: int
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=2, max_length=255)
    description: str | None = None


class SubcategoryUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=50)
    name: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = None


# ------------------------- Análisis -------------------------
class AnalysisCreate(BaseModel):
    report_id: int
    normative_id: int
    subcategory_id: int | None = None
    evaluation_type: str = "cumplimiento"
    condition: str | None = None
    context: dict[str, Any] = Field(default_factory=dict)
    notes: str | None = None


class ManualAnalysisCreate(BaseModel):
    normative_id: int
    subcategory_id: int | None = None
    condition: str | None = None
    context: dict[str, Any] = Field(default_factory=dict)
    notes: str | None = None
    sample_code: str = Field(min_length=1, max_length=160)
    report_name: str = Field(min_length=1, max_length=255)
    laboratory: str | None = Field(default=None, max_length=255)
    sample_date: date | None = None
    received_date: date | None = None
    report_notes: str | None = None
    results: list[ReportResultInput] = Field(default_factory=list)


class AnalysisResultOut(ORMModel):
    id: int
    report_result_id: int | None = None
    parameter_name: str
    norm_parameter_name: str | None = None
    result_value: float | None = None
    result_text: str | None = None
    result_qualifier: str | None = None
    unit: str | None = None
    converted_value: float | None = None
    converted_unit: str | None = None
    norm_value_text: str
    norm_operator: str | None = None
    norm_unit: str | None = None
    norm_reference: str | None = None
    status: str
    observation: str | None = None
    row_order: int


class AnalysisOut(ORMModel):
    id: int
    report_id: int
    normative_id: int
    subcategory_id: int | None = None
    evaluation_type: str
    condition: str | None = None
    context_json: dict[str, Any] = {}
    status: str
    total_evaluated: int
    total_applicable: int = 0
    found: int = 0
    not_found: int = 0
    compliant: int
    non_compliant: int
    not_evaluable: int
    compliance_percentage: float
    standard_version: str
    normative_label: str
    subcategory_label: str | None = None
    notes: str | None = None
    created_at: datetime
    results: list[AnalysisResultOut] = []
    report: ReportSummary | None = None


class AnalysisSummary(ORMModel):
    id: int
    report_id: int
    normative_id: int
    subcategory_id: int | None = None
    evaluation_type: str
    condition: str | None = None
    status: str
    total_evaluated: int
    total_applicable: int = 0
    found: int = 0
    not_found: int = 0
    compliant: int
    non_compliant: int
    not_evaluable: int
    compliance_percentage: float
    standard_version: str
    normative_label: str
    subcategory_label: str | None = None
    created_at: datetime
    report: ReportSummary | None = None


# ------------------------- Análisis inteligente (IA) -------------------------
class AIDocumentOut(BaseModel):
    filename: str
    file_type: str
    pages: int = 0
    pages_processed: int = 0
    text_chars: int = 0
    text_preview: str = ""
    tables: int = 0
    parameters_found: int = 0
    ocr_used: bool = False
    ocr_engine: str | None = None
    layout: str = "desconocido"
    methods: list[str] = Field(default_factory=list)
    extraction_seconds: float = 0.0
    size_bytes: int = 0
    status: str = "ok"
    failure_reason: str | None = None
    diagnostics: list[dict[str, Any]] = Field(default_factory=list)
    reports: list[dict[str, Any]] = Field(default_factory=list)


class AIMetadata(BaseModel):
    sample_code: str = Field(min_length=1, max_length=160)
    report_name: str = Field(min_length=1, max_length=255)
    laboratory: str | None = Field(default=None, max_length=255)
    report_number: str | None = Field(default=None, max_length=160)
    sample_type: str | None = Field(default=None, max_length=160)
    sample_origin: str | None = Field(default=None, max_length=255)
    applicant: str | None = Field(default=None, max_length=255)
    project: str | None = Field(default=None, max_length=400)
    sampling_time: str | None = Field(default=None, max_length=40)
    sample_date: date | None = None
    received_date: date | None = None
    analysis_date: date | None = None
    report_date: date | None = None
    reference_document: str | None = Field(default=None, max_length=400)
    responsible: str | None = Field(default=None, max_length=200)
    matrix: str | None = Field(default=None, max_length=160)
    notes: str | None = None


class AIItemPayload(BaseModel):
    id: str | None = None
    raw_parameter: str = Field(min_length=1, max_length=500)
    parameter_name: str | None = Field(default=None, max_length=255)
    parameter_key: str | None = Field(default=None, max_length=120)
    matched: bool | None = None
    match_method: str | None = Field(default=None, max_length=40)
    confidence: float | None = Field(default=None, ge=0, le=1)
    value_text: str | None = Field(default=None, max_length=255)
    value_numeric: float | None = None
    raw_value: str | None = Field(default=None, max_length=255)
    qualifier: str | None = Field(default=None, max_length=20)
    uncertainty: str | None = Field(default=None, max_length=40)
    unit: str | None = Field(default=None, max_length=80)
    unit_raw: str | None = Field(default=None, max_length=80)
    unit_compatible: bool | None = None
    unit_detected_from_value: bool = False
    basis: str | None = Field(default=None, max_length=30)
    method: str | None = Field(default=None, max_length=255)
    page: int | None = None
    location: str | None = Field(default=None, max_length=255)
    table_index: int | None = None
    row_index: int | None = None
    column_index: int | None = None
    sample_code: str | None = Field(default=None, max_length=160)
    sample_type: str | None = Field(default=None, max_length=20)
    report_key: str | None = Field(default=None, max_length=160)
    report_number: str | None = Field(default=None, max_length=160)
    parameter_code: str | None = Field(default=None, max_length=60)
    section: str | None = Field(default=None, max_length=160)
    column_header: str | None = Field(default=None, max_length=255)
    column_headers: dict[str, str] = Field(default_factory=dict)
    review_required: bool = False
    issues: list[str] = Field(default_factory=list)
    notes: str | None = None
    detection_limit: str | None = Field(default=None, max_length=80)
    alternatives: list[dict[str, Any]] = Field(default_factory=list)
    is_range: bool = False
    range_min: float | None = None
    range_max: float | None = None


class AIExtractionUpdate(BaseModel):
    metadata: AIMetadata | None = None
    items: list[AIItemPayload] | None = None


class AIExtractionSummary(ORMModel):
    id: int
    filename: str
    file_type: str
    status: str
    provider: str
    ocr_used: bool
    confidence: float
    needs_review: bool
    report_id: int | None = None
    analysis_id: int | None = None
    batch_id: str | None = None
    batch_index: int | None = None
    batch_total: int | None = None
    created_at: datetime
    updated_at: datetime
    stats: dict[str, Any] = Field(default_factory=dict)


class AIExtractionOut(AIExtractionSummary):
    document: AIDocumentOut
    metadata: AIMetadata
    items: list[AIItemPayload] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    stats: dict[str, Any] = Field(default_factory=dict)
    suggestions: dict[str, Any] = Field(default_factory=dict)


class AIConfirmRequest(BaseModel):
    metadata: AIMetadata | None = None
    items: list[AIItemPayload] | None = None
    normative_id: int | None = None
    subcategory_id: int | None = None
    condition: str | None = None
    context: dict[str, Any] = Field(default_factory=dict)
    notes: str | None = None
    run_comparison: bool = True
    include_control_samples: bool = False


class AIConfirmResponse(BaseModel):
    report: ReportOut | None = None
    analysis: AnalysisOut | None = None
    reports: list[ReportOut] = Field(default_factory=list)
    analyses: list[AnalysisOut] = Field(default_factory=list)
    extraction: AIExtractionOut


class AIBatchStatusOut(BaseModel):
    batch_id: str
    total: int
    pending: int = 0
    processing: int = 0
    completed: int = 0
    failed: int = 0
    items: list[AIExtractionSummary] = Field(default_factory=list)


class AICapabilitiesOut(BaseModel):
    enabled: bool
    ocr_available: bool
    ocr_engine: str | None = None
    llm_available: bool = False
    llm_provider: str = "none"
    llm_model: str | None = None
    llm_external: bool = False
    external_allowed: bool = False
    vision_available: bool = False
    vision_model: str | None = None
    supported_formats: list[str] = Field(default_factory=list)
    max_upload_mb: int = 20
    min_confidence: float = 0.55
    review_confidence: float = 0.80
    # Estado estructurado del OCR (Tesseract, idiomas, PyMuPDF). Se completa en
    # /api/ai/capabilities y se detalla en /api/ai/diagnostics.
    ocr: dict[str, Any] | None = None


# ------------------------- Entrenamiento de IA (solo admin) -------------------------
class AITrainingMetadata(BaseModel):
    sample_code: str | None = Field(default=None, max_length=160)
    report_name: str | None = Field(default=None, max_length=255)
    laboratory: str | None = Field(default=None, max_length=255)
    report_number: str | None = Field(default=None, max_length=160)
    sample_type: str | None = Field(default=None, max_length=160)
    sample_origin: str | None = Field(default=None, max_length=255)
    applicant: str | None = Field(default=None, max_length=255)
    project: str | None = Field(default=None, max_length=400)
    sampling_time: str | None = Field(default=None, max_length=40)
    sample_date: date | None = None
    received_date: date | None = None
    analysis_date: date | None = None
    report_date: date | None = None
    reference_document: str | None = Field(default=None, max_length=400)
    responsible: str | None = Field(default=None, max_length=200)
    matrix: str | None = Field(default=None, max_length=160)
    notes: str | None = None


class AITrainingUpdate(BaseModel):
    laboratory: str | None = Field(default=None, max_length=255)
    report_type: str | None = Field(default=None, max_length=120)
    structure: str | None = Field(default=None, max_length=60)
    notes: str | None = None
    metadata: AITrainingMetadata | None = None
    items: list[AIItemPayload] | None = None


class AITrainingSummary(BaseModel):
    id: int
    original_filename: str
    file_type: str
    laboratory: str | None = None
    report_type: str | None = None
    structure: str
    status: str
    is_active: bool
    notes: str | None = None
    item_count: int = 0
    corrected_item_count: int = 0
    profile_summary: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
    validated_at: datetime | None = None


class AITrainingOut(AITrainingSummary):
    original: dict[str, Any] = Field(default_factory=dict)
    corrected: dict[str, Any] = Field(default_factory=dict)
    profile: dict[str, Any] = Field(default_factory=dict)


class AITrainingListOut(BaseModel):
    items: list[AITrainingSummary] = Field(default_factory=list)
    total: int = 0
    limit: int = 50
    offset: int = 0


class AITrainingBatchOut(BaseModel):
    items: list[AITrainingOut] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    total: int = 0


class AITrainingRulesOut(BaseModel):
    example_count: int = 0
    parameter_aliases: dict[str, str] = Field(default_factory=dict)
    unit_aliases: dict[str, str] = Field(default_factory=dict)
    headers: dict[str, list[str]] = Field(default_factory=dict)
    wide_headers: list[str] = Field(default_factory=list)
    column_signatures: list[dict[str, Any]] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)


class AITrainingStatsOut(BaseModel):
    total: int = 0
    pending: int = 0
    validated: int = 0
    inactive: int = 0
    laboratories: list[str] = Field(default_factory=list)
    report_types: list[str] = Field(default_factory=list)
    structures: list[str] = Field(default_factory=list)


class AITrainingCapabilitiesOut(BaseModel):
    enabled: bool
    supported_formats: list[str] = Field(default_factory=list)
    max_upload_mb: int = 20
    examples: int = 0
    validated_examples: int = 0
