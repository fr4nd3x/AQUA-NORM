from __future__ import annotations

import pytest

from app.services.comparison import convert_basis, convert_units
from app.services.normalizer import (
    convert_value,
    infer_basis,
    normalize_parameter,
    normalize_unit,
    parse_value,
    unit_dimension,
)


def test_parse_value_variants() -> None:
    assert parse_value("<0.01").numeric == pytest.approx(0.01)
    assert parse_value("<0.01").qualifier == "<"
    assert parse_value("<= 0,05").qualifier == "<"
    assert parse_value("≥ 2").qualifier == ">"
    assert parse_value("0,05").numeric == pytest.approx(0.05)
    assert parse_value("1.2 x 10^3").numeric == pytest.approx(1200)
    assert parse_value("No detectado").is_absence is True
    assert parse_value("Ausencia").is_absence is True
    assert parse_value("Presencia").is_presence is True


def test_normalize_units_and_dimensions() -> None:
    assert normalize_unit("mg/l") == "mg/L"
    assert normalize_unit("ug/L") == "µg/L"
    assert normalize_unit("NMP/100 mL") == "NMP/100 mL"
    assert unit_dimension("mg/L") == "masa_volumen"
    assert unit_dimension("µg/L") == "masa_volumen"
    assert unit_dimension("NMP/100 mL") == "micro_100ml"
    assert unit_dimension("Unidad de pH") == "ph"
    assert unit_dimension("unidad desconocida") is None


def test_unit_conversion() -> None:
    assert convert_value(1, "mg/L", "ug/L") == pytest.approx(1000)
    assert convert_value(1000, "ug/L", "mg/L") == pytest.approx(1)
    assert convert_value(1, "mg/L", "UNT") is None
    assert convert_units(2.5, "mg/L", "µg/L") == pytest.approx(2500)


def test_basis_inference() -> None:
    assert infer_basis("Nitratos", "mg/L") == "NO3"
    assert infer_basis("Nitratos como N", "mg/L") == "NO3-N"
    assert infer_basis("NO3 expresado como N", "mg/L") == "NO3-N"
    assert infer_basis("Nitrito como N", "mg/L") == "NO2-N"
    assert infer_basis("Amonio como N", "mg/L") == "NH3-N"
    assert infer_basis("Nitrógeno amoniacal", "mg/L") == "NH3-N"
    assert infer_basis("Nitrógeno total", "mg/L") == "N"
    assert infer_basis("Alcalinidad", "mg CaCO3/L") == "CaCO3"


def test_basis_conversion() -> None:
    converted = convert_basis(10, "NO3-N", "NO3")
    assert converted == pytest.approx(10 * 62.0049 / 14.0067)
    assert convert_basis(10, "NO3", "NO3-N") == pytest.approx(10 * 14.0067 / 62.0049)
    assert convert_basis(10, "NO3", None) == 10
    assert convert_basis(10, None, "NO3") is None
    assert convert_basis(10, "NO3", "NH3") is not None


def test_parameter_normalization_keeps_aliases_distinct() -> None:
    nitrate = normalize_parameter("Nitratos")
    nitrite = normalize_parameter("Nitrito")
    assert nitrate.matched and nitrite.matched
    assert nitrate.parameter_key != nitrite.parameter_key

    alpha = normalize_parameter("Actividad global α")
    beta = normalize_parameter("Actividad global β")
    assert alpha.parameter_key != beta.parameter_key

    unknown = normalize_parameter("Sustancia inexistente XYZ")
    assert unknown.matched is False
    assert unknown.review_required is True
