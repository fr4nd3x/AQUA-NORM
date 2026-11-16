"""Conversión de modelos ORM a esquemas de respuesta con campos calculados."""

from __future__ import annotations

from ..models import (
    Analysis,
    LaboratoryReport,
    NormCategory,
    Normative,
    NormLimit,
    NormSubcategory,
    Parameter,
    User,
)
from ..schemas import (
    AnalysisOut,
    AnalysisResultOut,
    AnalysisSummary,
    CategoryOut,
    NormativeOut,
    NormLimitOut,
    ParameterOut,
    ReportOut,
    ReportResultOut,
    ReportSummary,
    SubcategoryOut,
    UserOut,
)


def user_out(user: User) -> UserOut:
    return UserOut.model_validate(user)


def parameter_out(parameter: Parameter) -> ParameterOut:
    return ParameterOut.model_validate(parameter)


def report_summary(report: LaboratoryReport) -> ReportSummary:
    summary = ReportSummary.model_validate(report)
    summary.results_count = len(report.results)
    summary.analyses_count = len(report.analyses)
    return summary


def report_out(report: LaboratoryReport) -> ReportOut:
    data = ReportOut.model_validate(report)
    data.results = [ReportResultOut.model_validate(result) for result in report.results]
    data.results_count = len(report.results)
    data.analyses_count = len(report.analyses)
    return data


def limit_out(limit: NormLimit) -> NormLimitOut:
    return NormLimitOut.model_validate(limit)


def subcategory_out(subcategory: NormSubcategory) -> SubcategoryOut:
    data = SubcategoryOut.model_validate(subcategory)
    data.limits_count = len(subcategory.limits)
    return data


def category_out(category: NormCategory) -> CategoryOut:
    data = CategoryOut.model_validate(category)
    data.subcategories = [subcategory_out(sub) for sub in category.subcategories]
    return data


def normative_out(normative: Normative, include_categories: bool = True) -> NormativeOut:
    data = NormativeOut.model_validate(normative)
    data.limits_count = len(normative.limits)
    data.categories = [category_out(category) for category in normative.categories] if include_categories else []
    return data


def analysis_summary(analysis: Analysis) -> AnalysisSummary:
    data = AnalysisSummary.model_validate(analysis)
    data.report = report_summary(analysis.report) if analysis.report is not None else None
    return data


def analysis_out(analysis: Analysis) -> AnalysisOut:
    data = AnalysisOut.model_validate(analysis)
    data.results = [AnalysisResultOut.model_validate(result) for result in analysis.results]
    data.report = report_summary(analysis.report) if analysis.report is not None else None
    return data
