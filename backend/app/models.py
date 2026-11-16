from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base



def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255))
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(30), default="analyst")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    reports: Mapped[list[LaboratoryReport]] = relationship(back_populates="owner")
    analyses: Mapped[list[Analysis]] = relationship(back_populates="owner")


class Parameter(Base):
    """Catálogo estandarizado de parámetros y sus alias de laboratorio."""

    __tablename__ = "parameters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    canonical_name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    parameter_key: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    category: Mapped[str] = mapped_column(String(120), default="General")
    default_unit: Mapped[str | None] = mapped_column(String(80), nullable=True)
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LaboratoryReport(Base):
    __tablename__ = "laboratory_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sample_code: Mapped[str] = mapped_column(String(160), index=True)
    report_name: Mapped[str] = mapped_column(String(255))
    laboratory: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sample_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    received_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_file: Mapped[str | None] = mapped_column(String(500), nullable=True)
    file_type: Mapped[str] = mapped_column(String(30), default="manual")
    status: Mapped[str] = mapped_column(String(40), default="procesado")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    owner: Mapped[User] = relationship(back_populates="reports")
    results: Mapped[list[ReportResult]] = relationship(
        back_populates="report", cascade="all, delete-orphan", order_by="ReportResult.row_order"
    )
    analyses: Mapped[list[Analysis]] = relationship(
        back_populates="report", cascade="all, delete-orphan"
    )


class ReportResult(Base):
    __tablename__ = "report_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("laboratory_reports.id", ondelete="CASCADE"), index=True)
    parameter_id: Mapped[int | None] = mapped_column(ForeignKey("parameters.id"), nullable=True)
    raw_parameter: Mapped[str] = mapped_column(String(500))
    parameter_name: Mapped[str] = mapped_column(String(255), index=True)
    parameter_key: Mapped[str] = mapped_column(String(120), index=True)
    value_text: Mapped[str | None] = mapped_column(String(120), nullable=True)
    value_numeric: Mapped[float | None] = mapped_column(Float, nullable=True)
    qualifier: Mapped[str | None] = mapped_column(String(20), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(80), nullable=True)
    basis: Mapped[str | None] = mapped_column(String(30), nullable=True)
    method: Mapped[str | None] = mapped_column(String(255), nullable=True)
    raw_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    row_order: Mapped[int] = mapped_column(Integer, default=0)
    review_required: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    report: Mapped[LaboratoryReport] = relationship(back_populates="results")
    parameter: Mapped[Parameter | None] = relationship()

    __table_args__ = (Index("ix_report_result_parameter", "report_id", "parameter_key"),)


class Normative(Base):
    __tablename__ = "normatives"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    short_name: Mapped[str] = mapped_column(String(120))
    authority: Mapped[str] = mapped_column(String(160))
    version: Mapped[str] = mapped_column(String(40))
    scope: Mapped[str] = mapped_column(String(255))
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    categories: Mapped[list[NormCategory]] = relationship(
        back_populates="normative", cascade="all, delete-orphan", order_by="NormCategory.order"
    )
    limits: Mapped[list[NormLimit]] = relationship(back_populates="normative", cascade="all, delete-orphan")


class NormCategory(Base):
    __tablename__ = "norm_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    normative_id: Mapped[int] = mapped_column(ForeignKey("normatives.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    order: Mapped[int] = mapped_column(Integer, default=0)

    normative: Mapped[Normative] = relationship(back_populates="categories")
    subcategories: Mapped[list[NormSubcategory]] = relationship(
        back_populates="category", cascade="all, delete-orphan", order_by="NormSubcategory.order"
    )

    __table_args__ = (UniqueConstraint("normative_id", "code", name="uq_norm_category_code"),)


class NormSubcategory(Base):
    __tablename__ = "norm_subcategories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("norm_categories.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    order: Mapped[int] = mapped_column(Integer, default=0)

    category: Mapped[NormCategory] = relationship(back_populates="subcategories")
    limits: Mapped[list[NormLimit]] = relationship(back_populates="subcategory")

    __table_args__ = (UniqueConstraint("category_id", "code", name="uq_norm_subcategory_code"),)


class NormLimit(Base):
    __tablename__ = "norm_limits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    normative_id: Mapped[int] = mapped_column(ForeignKey("normatives.id", ondelete="CASCADE"), index=True)
    subcategory_id: Mapped[int | None] = mapped_column(
        ForeignKey("norm_subcategories.id", ondelete="CASCADE"), nullable=True, index=True
    )
    parameter_key: Mapped[str] = mapped_column(String(120), index=True)
    parameter_name: Mapped[str] = mapped_column(String(255), index=True)
    parameter_type: Mapped[str] = mapped_column(String(120), default="General")
    operator: Mapped[str] = mapped_column(String(30))
    limit_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    limit_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(80), nullable=True)
    basis: Mapped[str | None] = mapped_column(String(30), nullable=True)
    value_text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    condition: Mapped[str | None] = mapped_column(String(255), nullable=True)
    annex: Mapped[str | None] = mapped_column(String(160), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    special_rule: Mapped[str | None] = mapped_column(String(80), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    normative: Mapped[Normative] = relationship(back_populates="limits")
    subcategory: Mapped[NormSubcategory | None] = relationship(back_populates="limits")

    __table_args__ = (
        Index("ix_norm_limit_lookup", "normative_id", "subcategory_id", "parameter_key"),
    )


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("laboratory_reports.id", ondelete="CASCADE"), index=True)
    normative_id: Mapped[int] = mapped_column(ForeignKey("normatives.id"), index=True)
    subcategory_id: Mapped[int | None] = mapped_column(
        ForeignKey("norm_subcategories.id"), nullable=True, index=True
    )
    evaluation_type: Mapped[str] = mapped_column(String(80), default="cumplimiento")
    condition: Mapped[str | None] = mapped_column(String(120), nullable=True)
    context_json: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(40), default="completado")
    total_evaluated: Mapped[int] = mapped_column(Integer, default=0)
    total_applicable: Mapped[int] = mapped_column(Integer, default=0)
    found: Mapped[int] = mapped_column(Integer, default=0)
    not_found: Mapped[int] = mapped_column(Integer, default=0)
    compliant: Mapped[int] = mapped_column(Integer, default=0)
    non_compliant: Mapped[int] = mapped_column(Integer, default=0)
    not_evaluable: Mapped[int] = mapped_column(Integer, default=0)
    compliance_percentage: Mapped[float] = mapped_column(Float, default=0.0)
    standard_version: Mapped[str] = mapped_column(String(160))
    normative_label: Mapped[str] = mapped_column(String(255))
    subcategory_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    report: Mapped[LaboratoryReport] = relationship(back_populates="analyses")
    normative: Mapped[Normative] = relationship()
    subcategory: Mapped[NormSubcategory | None] = relationship()
    owner: Mapped[User] = relationship(back_populates="analyses")
    results: Mapped[list[AnalysisResult]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", order_by="AnalysisResult.row_order"
    )


class AnalysisResult(Base):
    __tablename__ = "analysis_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analyses.id", ondelete="CASCADE"), index=True)
    report_result_id: Mapped[int | None] = mapped_column(ForeignKey("report_results.id"), nullable=True)
    parameter_name: Mapped[str] = mapped_column(String(255))
    norm_parameter_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    result_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    result_text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    result_qualifier: Mapped[str | None] = mapped_column(String(20), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(80), nullable=True)
    converted_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    converted_unit: Mapped[str | None] = mapped_column(String(80), nullable=True)
    norm_value_text: Mapped[str] = mapped_column(String(255))
    norm_operator: Mapped[str | None] = mapped_column(String(30), nullable=True)
    norm_unit: Mapped[str | None] = mapped_column(String(80), nullable=True)
    norm_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(30), index=True)
    observation: Mapped[str | None] = mapped_column(Text, nullable=True)
    row_order: Mapped[int] = mapped_column(Integer, default=0)

    analysis: Mapped[Analysis] = relationship(back_populates="results")


class AIExtraction(Base):
    """Sesión de análisis inteligente de un documento de laboratorio.

    Conserva la extracción original, la estandarización, las alertas de
    validación y la trazabilidad. El informe y el análisis normativo se crean
    sólo cuando el usuario confirma la vista previa.
    """

    __tablename__ = "ai_extractions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    report_id: Mapped[int | None] = mapped_column(
        ForeignKey("laboratory_reports.id", ondelete="SET NULL"), nullable=True, index=True
    )
    analysis_id: Mapped[int | None] = mapped_column(
        ForeignKey("analyses.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source_file: Mapped[str | None] = mapped_column(String(500), nullable=True)
    filename: Mapped[str] = mapped_column(String(255))
    file_type: Mapped[str] = mapped_column(String(30), default="pdf")
    batch_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    batch_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    batch_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="extraido")
    provider: Mapped[str] = mapped_column(String(80), default="deterministico")
    ocr_used: Mapped[bool] = mapped_column(Boolean, default=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=True)
    document_json: Mapped[dict] = mapped_column(JSON, default=dict)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    items_json: Mapped[list] = mapped_column(JSON, default=list)
    warnings_json: Mapped[list] = mapped_column(JSON, default=list)
    stats_json: Mapped[dict] = mapped_column(JSON, default=dict)
    suggestions_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    owner: Mapped[User] = relationship()
    report: Mapped[LaboratoryReport | None] = relationship()
    analysis: Mapped[Analysis | None] = relationship()


class AITrainingExample(Base):
    """Ejemplo validado para el aprendizaje asistido de informes.

    La extracción original de la IA se conserva intacta en ``original_json``.
    Las correcciones del administrador viven en ``corrected_json`` y el perfil
    reutilizable derivado en ``profile_json``. Nunca se sobrescribe la versión
    original: ambos documentos quedan disponibles para trazabilidad y auditoría.
    """

    __tablename__ = "ai_training_examples"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    source_file: Mapped[str] = mapped_column(String(500))
    file_type: Mapped[str] = mapped_column(String(30), default="pdf")
    laboratory: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    report_type: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    structure: Mapped[str] = mapped_column(String(60), default="desconocida")
    status: Mapped[str] = mapped_column(String(40), default="pendiente", index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_json: Mapped[dict] = mapped_column(JSON, default=dict)
    corrected_json: Mapped[dict] = mapped_column(JSON, default=dict)
    profile_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    owner: Mapped[User] = relationship()


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(80))
    entity: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    user: Mapped[User | None] = relationship()
