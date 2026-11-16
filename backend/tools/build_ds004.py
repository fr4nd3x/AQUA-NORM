"""Genera backend/app/data/ds004.json a partir de los Anexos del D.S. 004-2017-MINAM.

Los valores se transcribieron de las tablas oficiales. El símbolo ** del
documento (parámetro que no aplica a la subcategoría) se omite de la base
evaluable en lugar de representarse con un límite ficticio.
"""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "app" / "data" / "ds004.json"


def lim(name, max=None, min=None, unit="mg/L", op=None, notes=None, cond=None,
        basis=None, ptype=None, special=None, value=None):
    if op is None:
        if min is not None and max is not None:
            op = "range"
        elif max is not None:
            op = "lte"
        elif min is not None:
            op = "gte"
        else:
            op = "eq"
    item = {"parameter": name, "operator": op, "unit": unit}
    if max is not None:
        item["max"] = max
    if min is not None:
        item["min"] = min
    if value is not None:
        item["value_text"] = value
    if notes:
        item["notes"] = notes
    if cond:
        item["condition"] = cond
    if basis:
        item["basis"] = basis
    if ptype:
        item["parameter_type"] = ptype
    if special:
        item["special_rule"] = special
    return item


def group(name, limits, ptype="Físico-químico"):
    return {"name": name, "parameter_type": ptype, "limits": limits}


def sub(code, name, groups, description=""):
    return {"code": code, "name": name, "description": description or name, "groups": groups}


def cat(code, name, description, subs):
    return {"code": code, "name": name, "description": description, "subcategories": subs}


def drop(groups, names):
    for g in groups:
        g["limits"] = [x for x in g["limits"] if x["parameter"] not in names]


# ---------------------------------------------------------------------------
# Categoría 1
# ---------------------------------------------------------------------------
A1_FISICO = [
    lim("Aceites y grasas", max=0.5),
    lim("Cianuro total", max=0.07, notes="A1: cianuro total."),
    lim("Cloruros", max=250),
    lim("Color", max=15, unit="UCV", notes="Color verdadero, escala Pt/Co."),
    lim("Conductividad", max=1500, unit="µS/cm"),
    lim("Demanda bioquímica de oxígeno (DBO5)", max=3),
    lim("Dureza total", max=500),
    lim("Demanda química de oxígeno (DQO)", max=10),
    lim("Fenoles", max=0.003),
    lim("Fluoruros", max=1.5),
    lim("Fósforo total", max=0.1),
    lim("Materiales flotantes de origen antropogénico", op="absence", unit="—", value="Ausencia de material flotante de origen antrópico"),
    lim("Nitratos", max=50, unit="mg NO3/L", basis="NO3"),
    lim("Nitritos", max=3, unit="mg NO2/L", basis="NO2"),
    lim("Amoniaco- N", max=1.5, unit="mg N/L", basis="N"),
    lim("Oxígeno disuelto", min=6, notes="Valor mínimo."),
    lim("pH", min=6.5, max=8.5, unit="Unidad de pH"),
    lim("Sólidos disueltos totales", max=1000),
    lim("Sulfatos", max=250),
    lim("Temperatura", op="variation", max=3, unit="°C", notes="Δ 3 °C respecto del promedio mensual multianual del área evaluada."),
    lim("Turbiedad", max=5, unit="UNT"),
]

A2_FISICO = [
    lim("Aceites y grasas", max=1.7),
    lim("Cianuro libre", max=0.2),
    lim("Cloruros", max=250),
    lim("Color", max=100, unit="UCV", notes="100 para aguas claras; sin cambio anormal para aguas con coloración natural."),
    lim("Conductividad", max=1600, unit="µS/cm"),
    lim("Demanda bioquímica de oxígeno (DBO5)", max=5),
    lim("Demanda química de oxígeno (DQO)", max=20),
    lim("Fósforo total", max=0.15),
    lim("Materiales flotantes de origen antropogénico", op="absence", unit="—", value="Ausencia de material flotante de origen antrópico"),
    lim("Nitratos", max=50, unit="mg NO3/L", basis="NO3"),
    lim("Nitritos", max=3, unit="mg NO2/L", basis="NO2"),
    lim("Amoniaco- N", max=1.5, unit="mg N/L", basis="N"),
    lim("Oxígeno disuelto", min=5, notes="Valor mínimo."),
    lim("pH", min=5.5, max=9.0, unit="Unidad de pH"),
    lim("Sólidos disueltos totales", max=1000),
    lim("Sulfatos", max=500),
    lim("Temperatura", op="variation", max=3, unit="°C", notes="Δ 3 °C."),
    lim("Turbiedad", max=100, unit="UNT"),
]

A3_FISICO = [
    lim("Aceites y grasas", max=1.7),
    lim("Cianuro libre", max=0.2),
    lim("Cloruros", max=250),
    lim("Demanda bioquímica de oxígeno (DBO5)", max=10),
    lim("Demanda química de oxígeno (DQO)", max=30),
    lim("Fósforo total", max=0.15),
    lim("Materiales flotantes de origen antropogénico", op="absence", unit="—", value="Ausencia de material flotante de origen antrópico"),
    lim("Nitratos", max=50, unit="mg NO3/L", basis="NO3"),
    lim("Oxígeno disuelto", min=4, notes="Valor mínimo."),
    lim("pH", min=5.5, max=9.0, unit="Unidad de pH"),
    lim("Sólidos disueltos totales", max=1500),
]

A1_INORG = [
    lim("Aluminio", max=0.9), lim("Antimonio", max=0.02), lim("Arsénico", max=0.01),
    lim("Bario", max=0.7), lim("Berilio", max=0.012), lim("Boro", max=2.4),
    lim("Cadmio", max=0.003), lim("Cobre", max=2), lim("Cromo total", max=0.05),
    lim("Hierro", max=0.3), lim("Manganeso", max=0.4), lim("Mercurio", max=0.001),
    lim("Molibdeno", max=0.07), lim("Níquel", max=0.07), lim("Plomo", max=0.01),
    lim("Selenio", max=0.04), lim("Uranio", max=0.02), lim("Zinc", max=3),
]
A2_INORG = [
    lim("Aluminio", max=5), lim("Antimonio", max=0.02), lim("Arsénico", max=0.01),
    lim("Bario", max=1), lim("Berilio", max=0.04), lim("Boro", max=2.4),
    lim("Cadmio", max=0.005), lim("Cobre", max=2), lim("Cromo total", max=0.05),
    lim("Hierro", max=1), lim("Manganeso", max=0.4), lim("Mercurio", max=0.002),
    lim("Plomo", max=0.05), lim("Selenio", max=0.04), lim("Uranio", max=0.02), lim("Zinc", max=5),
]
A3_INORG = [
    lim("Aluminio", max=5), lim("Antimonio", max=0.02), lim("Arsénico", max=0.15),
    lim("Berilio", max=0.1), lim("Boro", max=2.4), lim("Cadmio", max=0.01),
    lim("Cobre", max=2), lim("Cromo total", max=0.05), lim("Hierro", max=5),
    lim("Manganeso", max=0.5), lim("Mercurio", max=0.002), lim("Plomo", max=0.05),
    lim("Selenio", max=0.05), lim("Uranio", max=0.02), lim("Zinc", max=5),
]
A1_ORG = [
    lim("Hidrocarburos totales de petróleo", max=0.01),
    lim("Trihalometanos totales", max=1.0, notes="Suma de cocientes respecto de los ECA individuales ≤ 1."),
    lim("Bromoformo", max=0.1), lim("Cloroformo", max=0.3),
    lim("Dibromoclorometano", max=0.1), lim("Bromodiclorometano", max=0.06),
    lim("1,1,1-Tricloroetano", max=0.2), lim("1,1-Dicloroeteno", max=0.03),
    lim("1,2-Dicloroetano", max=0.03), lim("1,2-Diclorobenceno", max=1),
    lim("Hexaclorobutadieno", max=0.0006), lim("Tetracloroeteno", max=0.04),
    lim("Tetracloruro de carbono", max=0.004), lim("Tricloroeteno", max=0.07),
    lim("Benceno", max=0.01), lim("Etilbenceno", max=0.3), lim("Tolueno", max=0.7),
    lim("Xilenos", max=0.5), lim("Benzo(a)pireno", max=0.0007),
    lim("Pentaclorofenol (PCP)", max=0.009), lim("Malatión", max=0.19),
    lim("Aldrín + Dieldrín", max=0.00003), lim("Clordano", max=0.0002),
    lim("DDT", max=0.001, notes="Dicloro difenil tricloroetano."),
    lim("Endrin", max=0.0006), lim("Heptacloro + Heptacloro Epóxido", max=0.00003),
    lim("Lindano", max=0.002), lim("Aldicarb", max=0.01),
    lim("Microcistina-LR", max=0.001), lim("Bifenilos policlorados (PCB)", max=0.0005),
]
A2_ORG = [
    lim("Hidrocarburos totales de petróleo", max=0.2),
    lim("Trihalometanos totales", max=1.0, notes="Suma de cocientes ≤ 1."),
    lim("1,1,1-Tricloroetano", max=0.2), lim("1,2-Dicloroetano", max=0.03),
    lim("Hexaclorobutadieno", max=0.0006), lim("Tetracloruro de carbono", max=0.004),
    lim("Tricloroeteno", max=0.07), lim("Benceno", max=0.01), lim("Etilbenceno", max=0.3),
    lim("Tolueno", max=0.7), lim("Xilenos", max=0.5), lim("Benzo(a)pireno", max=0.0007),
    lim("Pentaclorofenol (PCP)", max=0.009), lim("Malatión", max=0.0001),
    lim("Aldrín + Dieldrín", max=0.00003), lim("Clordano", max=0.0002),
    lim("DDT", max=0.001), lim("Endrin", max=0.0006),
    lim("Heptacloro + Heptacloro Epóxido", max=0.00003), lim("Lindano", max=0.002),
    lim("Aldicarb", max=0.01), lim("Microcistina-LR", max=0.001),
    lim("Bifenilos policlorados (PCB)", max=0.0005),
]
A3_ORG = [
    lim("Hidrocarburos totales de petróleo", max=1.0),
    lim("Trihalometanos totales", max=1.0, notes="Suma de cocientes ≤ 1."),
]
A1_MICRO = [
    lim("Coliformes totales", max=50, unit="NMP/100 mL"),
    lim("Coliformes termotolerantes", max=20, unit="NMP/100 mL"),
    lim("Formas parasitarias", max=0, unit="N° organismo/L"),
    lim("Escherichia coli", max=0, unit="NMP/100 mL"),
    lim("Vibrio cholerae", op="absence", unit="Presencia/100 mL", value="Ausencia"),
    lim("Organismos de vida libre", max=0, unit="N° organismo/L"),
]
A2_MICRO = [
    lim("Coliformes termotolerantes", max=2000, unit="NMP/100 mL"),
    lim("Vibrio cholerae", op="absence", unit="Presencia/100 mL", value="Ausencia"),
    lim("Organismos de vida libre", max=5000000, unit="N° organismo/L", op="lt", notes="<5x10^6."),
]
A3_MICRO = [
    lim("Coliformes termotolerantes", max=20000, unit="NMP/100 mL"),
    lim("Vibrio cholerae", op="absence", unit="Presencia/100 mL", value="Ausencia"),
    lim("Organismos de vida libre", max=5000000, unit="N° organismo/L", op="lt", notes="<5x10^6."),
]

B1_FISICO = [
    lim("Aceites y grasas", op="absence", unit="—", value="Ausencia de película visible"),
    lim("Cianuro libre", max=0.022), lim("Cianuro Wad", max=0.08),
    lim("Color", op="eq", unit="—", value="Sin cambio normal"),
    lim("Demanda bioquímica de oxígeno (DBO5)", max=5),
    lim("Demanda química de oxígeno (DQO)", max=30),
    lim("Detergentes (SAAM)", max=0.5),
    lim("Materiales flotantes de origen antropogénico", op="absence", unit="—", value="Ausencia de material flotante"),
    lim("Nitratos", max=10, unit="mg NO3-N/L", basis="NO3-N"),
    lim("Nitritos", max=1, unit="mg NO2-N/L", basis="NO2-N"),
    lim("Olor", op="eq", unit="—", value="Aceptable"),
    lim("Oxígeno disuelto", min=5, notes="Valor mínimo."),
    lim("pH", min=6.0, max=9.0, unit="Unidad de pH"),
    lim("Sulfuros", max=0.05),
    lim("Turbiedad", max=100, unit="UNT"),
]
B2_FISICO = [
    lim("Cianuro libre", max=0.022),
    lim("Color", op="eq", unit="—", value="Sin cambio normal"),
    lim("Demanda bioquímica de oxígeno (DBO5)", max=10),
    lim("Demanda química de oxígeno (DQO)", max=50),
    lim("Detergentes (SAAM)", op="eq", unit="—", value="Ausencia de espuma persistente"),
    lim("Materiales flotantes de origen antropogénico", op="absence", unit="—", value="Ausencia de material flotante"),
    lim("Oxígeno disuelto", min=4, notes="Valor mínimo."),
]
B1_INORG = [
    lim("Aluminio", max=0.2), lim("Antimonio", max=0.006), lim("Arsénico", max=0.01),
    lim("Bario", max=0.7), lim("Berilio", max=0.04), lim("Boro", max=0.5),
    lim("Cadmio", max=0.01), lim("Cobre", max=2), lim("Cromo total", max=0.05),
    lim("Cromo VI", max=0.05), lim("Hierro", max=0.3), lim("Manganeso", max=0.1),
    lim("Mercurio", max=0.001), lim("Níquel", max=0.02), lim("Plata", max=0.01),
    lim("Plomo", max=0.01), lim("Selenio", max=0.01), lim("Uranio", max=0.02),
    lim("Vanadio", max=0.1), lim("Zinc", max=3),
]
B2_INORG = [lim("Plata", max=0.05), lim("Uranio", max=0.02), lim("Vanadio", max=0.1)]
B1_MICRO = [
    lim("Coliformes termotolerantes", max=200, unit="NMP/100 mL"),
    lim("Escherichia coli", op="absence", unit="NMP/100 mL", value="Ausencia"),
    lim("Formas parasitarias", max=0, unit="N° organismo/L"),
    lim("Giardia duodenalis", op="absence", unit="N° organismo/L", value="Ausencia"),
    lim("Enterococos intestinales", max=200, unit="NMP/100 mL"),
    lim("Salmonella spp", max=0, unit="Presencia/100 mL"),
    lim("Vibrio cholerae", op="absence", unit="Presencia/100 mL", value="Ausencia"),
]
B2_MICRO = [
    lim("Coliformes termotolerantes", max=1000, unit="NMP/100 mL"),
    lim("Escherichia coli", op="absence", unit="NMP/100 mL", value="Ausencia"),
    lim("Giardia duodenalis", op="absence", unit="N° organismo/L", value="Ausencia"),
    lim("Salmonella spp", max=0, unit="Presencia/100 mL"),
    lim("Vibrio cholerae", op="absence", unit="Presencia/100 mL", value="Ausencia"),
]

# ---------------------------------------------------------------------------
# Categoría 2
# ---------------------------------------------------------------------------
C1_FISICO = [
    lim("Aceites y grasas", max=1.0), lim("Cianuro Wad", max=0.004),
    lim("Color", max=100, unit="UCV", notes="100 para aguas claras; sin cambio anormal para aguas con coloración natural."),
    lim("Materiales flotantes de origen antropogénico", op="absence", unit="—", value="Ausencia de material flotante"),
    lim("Fósforo total", max=0.062), lim("Nitratos", max=16, unit="mg NO3/L", basis="NO3"),
    lim("Oxígeno disuelto", min=4, notes="Valor mínimo."),
    lim("pH", min=7.0, max=8.5, unit="Unidad de pH"),
    lim("Sólidos suspendidos totales", max=80), lim("Sulfuros", max=0.05),
    lim("Temperatura", op="variation", max=3, unit="°C", notes="Δ 3 °C."),
]
C1_INORG = [
    lim("Amoniaco total", op="special", unit="mg NH3/L", special="ammonia_eca_freshwater", notes="Aplicar Tabla N° 1 de amoniaco total en función de pH y temperatura."),
    lim("Antimonio", max=0.64), lim("Arsénico", max=0.05), lim("Boro", max=5),
    lim("Cadmio", max=0.01), lim("Cobre", max=0.0031), lim("Cromo VI", max=0.05),
    lim("Mercurio", max=0.00094), lim("Níquel", max=0.0082), lim("Plomo", max=0.0081),
    lim("Selenio", max=0.071), lim("Zinc", max=0.081),
]
C1_ORG = [
    lim("Hidrocarburos totales de petróleo", max=0.007, notes="Fracción aromática."),
    lim("Bifenilos policlorados (PCB)", max=0.00003),
    lim("Hidrocarburos de petróleo", op="eq", unit="—", value="No visible"),
]
C1_MICRO = [
    lim("Coliformes termotolerantes", max=14, unit="NMP/100 mL", cond="Área aprobada", notes="Área aprobada: ≤14 NMP/100 mL."),
    lim("Coliformes termotolerantes", max=88, unit="NMP/100 mL", cond="Área restringida", notes="Área restringida: ≤88 NMP/100 mL."),
]
C2_FISICO = [
    lim("Aceites y grasas", max=1.0), lim("Cianuro Wad", max=0.004),
    lim("Color", max=100, unit="UCV", notes="100 para aguas claras."),
    lim("Materiales flotantes de origen antropogénico", op="absence", unit="—", value="Ausencia de material flotante"),
    lim("Demanda bioquímica de oxígeno (DBO5)", max=10),
    lim("Fósforo total", max=0.062), lim("Nitratos", max=16, unit="mg NO3/L", basis="NO3"),
    lim("Oxígeno disuelto", min=3, notes="Valor mínimo."),
    lim("pH", min=6.8, max=8.5, unit="Unidad de pH"),
    lim("Sólidos suspendidos totales", max=60), lim("Sulfuros", max=0.05),
    lim("Temperatura", op="variation", max=3, unit="°C", notes="Δ 3 °C."),
]
C2_INORG = [
    lim("Amoniaco total", op="special", unit="mg NH3/L", special="ammonia_eca_freshwater"),
    lim("Antimonio", max=0.64), lim("Arsénico", max=0.05), lim("Boro", max=5),
    lim("Cadmio", max=0.01), lim("Cobre", max=0.05), lim("Cromo VI", max=0.05),
    lim("Mercurio", max=0.0001), lim("Níquel", max=0.1), lim("Plomo", max=0.0081),
    lim("Selenio", max=0.071), lim("Zinc", max=0.081),
]
C2_ORG = [
    lim("Hidrocarburos totales de petróleo", max=0.007, notes="Fracción aromática."),
    lim("Bifenilos policlorados (PCB)", max=0.00003),
    lim("Hidrocarburos de petróleo", op="eq", unit="—", value="No visible"),
]
C2_MICRO = [lim("Coliformes termotolerantes", max=30, unit="NMP/100 mL")]
C3_FISICO = [
    lim("Aceites y grasas", max=2.0), lim("Demanda bioquímica de oxígeno (DBO5)", max=10),
    lim("Oxígeno disuelto", min=2.5, notes="Valor mínimo."),
    lim("pH", min=6.8, max=8.5, unit="Unidad de pH"),
    lim("Sólidos suspendidos totales", max=70), lim("Sulfuros", max=0.05),
    lim("Temperatura", op="variation", max=3, unit="°C", notes="Δ 3 °C."),
]
C3_INORG = [
    lim("Amoniaco total", op="special", unit="mg NH3/L", special="ammonia_eca_freshwater"),
    lim("Antimonio", max=0.64), lim("Arsénico", max=0.05), lim("Cobre", max=0.05),
    lim("Cromo VI", max=0.05), lim("Mercurio", max=0.0018), lim("Níquel", max=0.074),
    lim("Plomo", max=0.03), lim("Zinc", max=0.12),
]
C3_ORG = [
    lim("Hidrocarburos totales de petróleo", max=0.01, notes="Fracción aromática."),
    lim("Bifenilos policlorados (PCB)", max=0.00003),
    lim("Hidrocarburos de petróleo", op="eq", unit="—", value="No visible"),
]
C3_MICRO = [lim("Coliformes termotolerantes", max=1000, unit="NMP/100 mL")]
C4_FISICO = [
    lim("Aceites y grasas", max=1.0), lim("Cianuro Wad", max=0.0052),
    lim("Color", max=100, unit="UCV", notes="100 para aguas claras."),
    lim("Materiales flotantes de origen antropogénico", op="absence", unit="—", value="Ausencia de material flotante"),
    lim("Demanda bioquímica de oxígeno (DBO5)", max=10),
    lim("Fósforo total", max=0.025), lim("Nitratos", max=13, unit="mg NO3/L", basis="NO3"),
    lim("Oxígeno disuelto", min=5, notes="Valor mínimo."),
    lim("pH", min=6.0, max=9.0, unit="Unidad de pH"),
    lim("Sulfuros", max=0.05),
    lim("Temperatura", op="variation", max=3, unit="°C", notes="Δ 3 °C."),
]
C4_INORG = [
    lim("Amoniaco total", op="special", unit="mg NH3/L", special="ammonia_eca_freshwater"),
    lim("Arsénico", max=0.1), lim("Boro", max=0.75), lim("Cadmio", max=0.01),
    lim("Cobre", max=0.2), lim("Cromo VI", max=0.10), lim("Mercurio", max=0.00077),
    lim("Níquel", max=0.052), lim("Plomo", max=0.0025), lim("Selenio", max=0.005),
    lim("Talio", max=0.0008), lim("Zinc", max=1.0),
]
C4_ORG = [lim("Bifenilos policlorados (PCB)", max=0.000014)]
C4_MICRO = [lim("Coliformes termotolerantes", max=200, unit="NMP/100 mL")]

# ---------------------------------------------------------------------------
# Categoría 3
# ---------------------------------------------------------------------------
D1_FISICO = [
    lim("Aceites y grasas", max=5), lim("Bicarbonatos", max=518), lim("Cianuro Wad", max=0.1),
    lim("Cloruros", max=500), lim("Color", max=100, unit="UCV", notes="100 para aguas claras."),
    lim("Conductividad", max=2500, unit="µS/cm"),
    lim("Demanda bioquímica de oxígeno (DBO5)", max=15), lim("Demanda química de oxígeno (DQO)", max=40),
    lim("Detergentes (SAAM)", max=0.2), lim("Fenoles", max=0.002), lim("Fluoruros", max=1),
    lim("Nitratos + Nitritos", max=100, unit="mg NO3-N/L", basis="N"),
    lim("Nitritos", max=10, unit="mg NO2-N/L", basis="NO2-N"),
    lim("Oxígeno disuelto", min=4, notes="Valor mínimo."),
    lim("pH", min=6.5, max=8.5, unit="Unidad de pH"), lim("Sulfatos", max=1000),
    lim("Temperatura", op="variation", max=3, unit="°C", notes="Δ 3 °C."), lim("Aluminio", max=5),
]
D1_INORG = [
    lim("Arsénico", max=0.1), lim("Bario", max=0.7), lim("Berilio", max=0.1), lim("Boro", max=1),
    lim("Cadmio", max=0.01), lim("Cobre", max=0.2), lim("Cobalto", max=0.05),
    lim("Cromo total", max=0.1), lim("Hierro", max=5), lim("Litio", max=2.5),
    lim("Manganeso", max=0.2), lim("Mercurio", max=0.001), lim("Níquel", max=0.2),
    lim("Plomo", max=0.05), lim("Selenio", max=0.02), lim("Zinc", max=2),
]
D1_ORG = [
    lim("Bifenilos policlorados (PCB)", max=0.04, unit="µg/L"), lim("Paratión", max=35, unit="µg/L"),
    lim("Aldrín", max=0.004, unit="µg/L"), lim("Clordano", max=0.006, unit="µg/L"),
    lim("DDT", max=0.001, unit="µg/L"), lim("Dieldrín", max=0.5, unit="µg/L"),
    lim("Endosulfán", max=0.01, unit="µg/L"), lim("Endrin", max=0.004, unit="µg/L"),
    lim("Heptacloro y Heptacloro Epóxido", max=0.01, unit="µg/L"),
    lim("Lindano", max=4, unit="µg/L"), lim("Aldicarb", max=1, unit="µg/L"),
]
D1_MICRO_NR = [
    lim("Coliformes termotolerantes", max=1000, unit="NMP/100 mL", cond="Riego no restringido"),
    lim("Escherichia coli", max=1000, unit="NMP/100 mL", cond="Riego no restringido"),
    lim("Huevos de helmintos", max=1, unit="Huevo/L", cond="Riego no restringido"),
]
D1_MICRO_R = [
    lim("Coliformes termotolerantes", max=2000, unit="NMP/100 mL", cond="Riego restringido"),
    lim("Huevos de helmintos", max=1, unit="Huevo/L", cond="Riego restringido"),
]
D2_FISICO = [
    lim("Aceites y grasas", max=10), lim("Cianuro Wad", max=0.1),
    lim("Color", max=100, unit="UCV", notes="100 para aguas claras."),
    lim("Conductividad", max=5000, unit="µS/cm"),
    lim("Demanda bioquímica de oxígeno (DBO5)", max=15), lim("Demanda química de oxígeno (DQO)", max=40),
    lim("Detergentes (SAAM)", max=0.5), lim("Fenoles", max=0.01),
    lim("Nitratos + Nitritos", max=100, unit="mg NO3-N/L", basis="N"),
    lim("Nitritos", max=10, unit="mg NO2-N/L", basis="NO2-N"),
    lim("Oxígeno disuelto", min=5, notes="Valor mínimo."),
    lim("pH", min=6.5, max=8.4, unit="Unidad de pH"), lim("Sulfatos", max=1000),
    lim("Temperatura", op="variation", max=3, unit="°C", notes="Δ 3 °C."), lim("Aluminio", max=5),
]
D2_INORG = [
    lim("Arsénico", max=0.2), lim("Berilio", max=0.1), lim("Boro", max=5),
    lim("Cadmio", max=0.05), lim("Cobre", max=0.5), lim("Cobalto", max=1),
    lim("Cromo total", max=1), lim("Litio", max=2.5), lim("Magnesio", max=250),
    lim("Manganeso", max=0.2), lim("Mercurio", max=0.01), lim("Níquel", max=1),
    lim("Plomo", max=0.05), lim("Selenio", max=0.05), lim("Zinc", max=24),
]
D2_ORG = [
    lim("Bifenilos policlorados (PCB)", max=0.045, unit="µg/L"), lim("Paratión", max=35, unit="µg/L"),
    lim("Aldrín", max=0.7, unit="µg/L"), lim("Clordano", max=7, unit="µg/L"),
    lim("DDT", max=30, unit="µg/L"), lim("Dieldrín", max=0.5, unit="µg/L"),
    lim("Endosulfán", max=0.01, unit="µg/L"), lim("Endrin", max=0.2, unit="µg/L"),
    lim("Heptacloro y Heptacloro Epóxido", max=0.03, unit="µg/L"),
    lim("Lindano", max=4, unit="µg/L"), lim("Aldicarb", max=11, unit="µg/L"),
]
D2_MICRO = [lim("Coliformes termotolerantes", max=1000, unit="NMP/100 mL")]

# ---------------------------------------------------------------------------
# Categoría 4
# ---------------------------------------------------------------------------
def e_fisico(**kwargs):
    vals = {
        "aceites": 5.0, "cianuro": 0.0052, "color": 20, "clorofila": 0.008,
        "conductividad": 1000, "dbo": 5, "fenoles": 2.56, "fosforo": 0.035,
        "nitratos": 13, "nitrogeno": 0.315, "od": 5, "ph_min": 6.5, "ph_max": 9.0,
        "sst": 25, "sulfuros": 0.002, "temp": 3,
    }
    vals.update(kwargs)
    return [
        lim("Aceites y grasas", max=vals["aceites"], notes="MEH."),
        lim("Cianuro libre", max=vals["cianuro"]),
        lim("Color", max=vals["color"], unit="UCV", notes="20 para aguas claras."),
        lim("Clorofila A", max=vals["clorofila"]),
        lim("Conductividad", max=vals["conductividad"], unit="µS/cm"),
        lim("Demanda bioquímica de oxígeno (DBO5)", max=vals["dbo"]),
        lim("Fenoles", max=vals["fenoles"]),
        lim("Fósforo total", max=vals["fosforo"]),
        lim("Nitratos", max=vals["nitratos"], unit="mg NO3/L", basis="NO3"),
        lim("Amoniaco total", op="special", unit="mg NH3/L", special="ammonia_eca_freshwater"),
        lim("Nitrógeno total", max=vals["nitrogeno"]),
        lim("Oxígeno disuelto", min=vals["od"], notes="Valor mínimo."),
        lim("pH", min=vals["ph_min"], max=vals["ph_max"], unit="Unidad de pH"),
        lim("Sólidos suspendidos totales", max=vals["sst"]),
        lim("Sulfuros", max=vals["sulfuros"]),
        lim("Temperatura", op="variation", max=vals["temp"], unit="°C", notes="Δ °C respecto del promedio mensual multianual."),
    ]


def e_inorganicos(marine=False, bario=0.7):
    if marine:
        return [
            lim("Arsénico", max=0.036), lim("Bario", max=bario),
            lim("Cadmio disuelto", max=0.0088), lim("Cobre", max=0.05),
            lim("Cromo VI", max=0.05), lim("Mercurio", max=0.0001),
            lim("Níquel", max=0.0082), lim("Plomo", max=0.0081),
            lim("Selenio", max=0.071), lim("Zinc", max=0.081),
        ]
    return [
        lim("Antimonio", max=0.64), lim("Arsénico", max=0.15), lim("Bario", max=bario),
        lim("Cadmio disuelto", max=0.00025), lim("Cobre", max=0.1), lim("Cromo VI", max=0.011),
        lim("Mercurio", max=0.0001), lim("Níquel", max=0.052), lim("Plomo", max=0.0025),
        lim("Selenio", max=0.005), lim("Talio", max=0.0008), lim("Zinc", max=0.12),
    ]


def e_organicos(marine=False):
    if marine:
        return [
            lim("Hidrocarburos totales de petróleo", max=0.5),
            lim("Hexaclorobutadieno", max=0.0006), lim("Benceno", max=0.05),
            lim("Benzo(a)pireno", max=0.0001), lim("Antraceno", max=0.0004), lim("Fluoranteno", max=0.001),
            lim("Bifenilos policlorados (PCB)", max=0.00003), lim("Malatión", max=0.0001),
            lim("Clordano", max=0.000004), lim("DDT", max=0.000001),
            lim("Dieldrín", max=0.0000019), lim("Endosulfán", max=0.0000087),
            lim("Endrin", max=0.0000023), lim("Heptacloro", max=0.0000036),
            lim("Heptacloro Epóxido", max=0.0000036), lim("Pentaclorofenol (PCP)", max=0.001),
            lim("Aldicarb", max=0.00015),
        ]
    return [
        lim("Hidrocarburos totales de petróleo", max=0.5),
        lim("Hexaclorobutadieno", max=0.0006), lim("Benceno", max=0.05),
        lim("Benzo(a)pireno", max=0.0001), lim("Antraceno", max=0.0004), lim("Fluoranteno", max=0.001),
        lim("Bifenilos policlorados (PCB)", max=0.000014), lim("Malatión", max=0.0001),
        lim("Paratión", max=0.000013), lim("Aldrín", max=0.000004),
        lim("Clordano", max=0.0000043), lim("DDT", max=0.000001),
        lim("Dieldrín", max=0.000056), lim("Endosulfán", max=0.000056),
        lim("Endrin", max=0.000036), lim("Heptacloro", max=0.0000038),
        lim("Heptacloro Epóxido", max=0.0000038), lim("Lindano", max=0.00095),
        lim("Pentaclorofenol (PCP)", max=0.001), lim("Aldicarb", max=0.001),
    ]


E1_GROUPS = [
    group("Físicos-químicos", e_fisico()),
    group("Inorgánicos", e_inorganicos(False), "Inorgánico"),
    group("Orgánicos", e_organicos(False), "Orgánico"),
    group("Microbiológico", [lim("Coliformes termotolerantes", max=1000, unit="NMP/100 mL")], "Microbiológico"),
]
E2_COSTA_GROUPS = [
    group("Físicos-químicos", e_fisico(dbo=10, fosforo=0.05, sst=100)),
    group("Inorgánicos", e_inorganicos(False), "Inorgánico"),
    group("Orgánicos", e_organicos(False), "Orgánico"),
    group("Microbiológico", [lim("Coliformes termotolerantes", max=2000, unit="NMP/100 mL")], "Microbiológico"),
]
drop(E2_COSTA_GROUPS, {"Nitrógeno total", "Clorofila A"})
E2_SELVA_GROUPS = [
    group("Físicos-químicos", e_fisico(dbo=10, fosforo=0.05, sst=400)),
    group("Inorgánicos", e_inorganicos(False, bario=1), "Inorgánico"),
    group("Orgánicos", e_organicos(False), "Orgánico"),
    group("Microbiológico", [lim("Coliformes termotolerantes", max=2000, unit="NMP/100 mL")], "Microbiológico"),
]
drop(E2_SELVA_GROUPS, {"Nitrógeno total", "Clorofila A"})

E3_ESTUARIO_GROUPS = [
    group("Físicos-químicos", e_fisico(dbo=15, cianuro=0.001, fenoles=5.8, fosforo=0.124, nitratos=200, od=4, ph_min=6.8, ph_max=8.5, sst=100, temp=2, clorofila=0.0, conductividad=0.0)),
    group("Inorgánicos", e_inorganicos(True, bario=1), "Inorgánico"),
    group("Orgánicos", e_organicos(True), "Orgánico"),
    group("Microbiológico", [lim("Coliformes termotolerantes", max=1000, unit="NMP/100 mL")], "Microbiológico"),
]
drop(E3_ESTUARIO_GROUPS, {"Clorofila A", "Conductividad", "Color", "Nitrógeno total"})
for item in E3_ESTUARIO_GROUPS[0]["limits"]:
    if item["parameter"] == "Amoniaco total":
        item["special_rule"] = "ammonia_eca_marine"
        item["notes"] = "Aplicar Tabla N° 1 de amoniaco total en función de pH, temperatura y salinidad."

E3_MARINO_GROUPS = [
    group("Físicos-químicos", e_fisico(dbo=10, cianuro=0.001, fenoles=5.8, fosforo=0.062, nitratos=200, od=4, ph_min=6.8, ph_max=8.5, sst=30, temp=2, clorofila=0.0, conductividad=0.0)),
    group("Inorgánicos", e_inorganicos(True, bario=1), "Inorgánico"),
    group("Orgánicos", e_organicos(True), "Orgánico"),
    group("Microbiológico", [lim("Coliformes termotolerantes", max=2000, unit="NMP/100 mL")], "Microbiológico"),
]
drop(E3_MARINO_GROUPS, {"Clorofila A", "Conductividad", "Color", "Nitrógeno total"})
for item in E3_MARINO_GROUPS[0]["limits"]:
    if item["parameter"] == "Amoniaco total":
        item["special_rule"] = "ammonia_eca_marine"
        item["notes"] = "Aplicar Tabla N° 1 de amoniaco total en función de pH, temperatura y salinidad."

# ---------------------------------------------------------------------------
# Ensamblado
# ---------------------------------------------------------------------------
CATEGORIAS = [
    cat("1", "Categoría 1: Poblacional y recreacional",
        "Aguas superficiales destinadas a la producción de agua potable y aguas para recreación.", [
            sub("A1", "Subcategoría A1: Aguas potabilizables con desinfección", [
                group("Físicos-químicos", A1_FISICO), group("Inorgánicos", A1_INORG, "Inorgánico"),
                group("Orgánicos", A1_ORG, "Orgánico"), group("Microbiológicos y parasitológicos", A1_MICRO, "Microbiológico"),
            ]),
            sub("A2", "Subcategoría A2: Aguas potabilizables con tratamiento convencional", [
                group("Físicos-químicos", A2_FISICO), group("Inorgánicos", A2_INORG, "Inorgánico"),
                group("Orgánicos", A2_ORG, "Orgánico"), group("Microbiológicos y parasitológicos", A2_MICRO, "Microbiológico"),
            ]),
            sub("A3", "Subcategoría A3: Aguas potabilizables con tratamiento avanzado", [
                group("Físicos-químicos", A3_FISICO), group("Inorgánicos", A3_INORG, "Inorgánico"),
                group("Orgánicos", A3_ORG, "Orgánico"), group("Microbiológicos y parasitológicos", A3_MICRO, "Microbiológico"),
            ]),
            sub("B1", "Subcategoría B1: Recreación de contacto primario", [
                group("Físicos-químicos", B1_FISICO), group("Inorgánicos", B1_INORG, "Inorgánico"),
                group("Microbiológicos y parasitológicos", B1_MICRO, "Microbiológico"),
            ]),
            sub("B2", "Subcategoría B2: Recreación de contacto secundario", [
                group("Físicos-químicos", B2_FISICO), group("Inorgánicos", B2_INORG, "Inorgánico"),
                group("Microbiológicos y parasitológicos", B2_MICRO, "Microbiológico"),
            ]),
        ]),
    cat("2", "Categoría 2: Extracción, cultivo y otras actividades marino costeras y continentales",
        "Aguas marino costeras y continentales para extracción y cultivo de especies hidrobiológicas y actividades portuarias.", [
            sub("C1", "Subcategoría C1: Extracción y cultivo de moluscos, equinodermos y tunicados", [
                group("Físicos-químicos", C1_FISICO), group("Inorgánicos", C1_INORG, "Inorgánico"),
                group("Orgánicos", C1_ORG, "Orgánico"), group("Microbiológico", C1_MICRO, "Microbiológico"),
            ]),
            sub("C2", "Subcategoría C2: Extracción y cultivo de otras especies hidrobiológicas", [
                group("Físicos-químicos", C2_FISICO), group("Inorgánicos", C2_INORG, "Inorgánico"),
                group("Orgánicos", C2_ORG, "Orgánico"), group("Microbiológico", C2_MICRO, "Microbiológico"),
            ]),
            sub("C3", "Subcategoría C3: Actividades marino portuarias, industriales o de saneamiento", [
                group("Físicos-químicos", C3_FISICO), group("Inorgánicos", C3_INORG, "Inorgánico"),
                group("Orgánicos", C3_ORG, "Orgánico"), group("Microbiológico", C3_MICRO, "Microbiológico"),
            ]),
            sub("C4", "Subcategoría C4: Extracción y cultivo de especies hidrobiológicas en lagos o lagunas", [
                group("Físicos-químicos", C4_FISICO), group("Inorgánicos", C4_INORG, "Inorgánico"),
                group("Orgánicos", C4_ORG, "Orgánico"), group("Microbiológico", C4_MICRO, "Microbiológico"),
            ]),
        ]),
    cat("3", "Categoría 3: Riego de vegetales y bebida de animales",
        "Aguas para riego de vegetales y para bebida de animales.", [
            sub("D1-NR", "Subcategoría D1: Riego de vegetales - agua para riego no restringido", [
                group("Físicos-químicos", D1_FISICO), group("Inorgánicos", D1_INORG, "Inorgánico"),
                group("Orgánicos", D1_ORG, "Orgánico"), group("Microbiológico", D1_MICRO_NR, "Microbiológico"),
            ]),
            sub("D1-R", "Subcategoría D1: Riego de vegetales - agua para riego restringido", [
                group("Físicos-químicos", D1_FISICO), group("Inorgánicos", D1_INORG, "Inorgánico"),
                group("Orgánicos", D1_ORG, "Orgánico"), group("Microbiológico", D1_MICRO_R, "Microbiológico"),
            ]),
            sub("D2", "Subcategoría D2: Bebida de animales", [
                group("Físicos-químicos", D2_FISICO), group("Inorgánicos", D2_INORG, "Inorgánico"),
                group("Orgánicos", D2_ORG, "Orgánico"), group("Microbiológico", D2_MICRO, "Microbiológico"),
            ]),
        ]),
    cat("4", "Categoría 4: Conservación del ambiente acuático",
        "Aguas destinadas a la conservación de ecosistemas acuáticos.", [
            sub("E1", "Subcategoría E1: Lagunas y lagos", E1_GROUPS),
            sub("E2-CS", "Subcategoría E2: Ríos - Costa y sierra", E2_COSTA_GROUPS),
            sub("E2-S", "Subcategoría E2: Ríos - Selva", E2_SELVA_GROUPS),
            sub("E3-E", "Subcategoría E3: Ecosistemas costeros y marinos - Estuarios", E3_ESTUARIO_GROUPS),
            sub("E3-M", "Subcategoría E3: Ecosistemas costeros y marinos - Marinos", E3_MARINO_GROUPS),
        ]),
]

DATA = {
    "code": "DS004-2017-MINAM",
    "name": "Estándares de Calidad Ambiental (ECA) para Agua",
    "short_name": "D.S. N.° 004-2017-MINAM",
    "authority": "Ministerio del Ambiente (MINAM)",
    "version": "2017",
    "scope": "Cuerpos de agua superficial y marino costeros, según categoría y subcategoría de uso",
    "source_url": "https://cdn.www.gob.pe/uploads/document/file/12870/DS-004-2017-MINAM.pdf",
    "notes": "ECA para agua. No usar para agua de consumo humano: para ello corresponde el D.S. N.° 031-2010-SA. Los valores 'No aplica' (**) del documento oficial se omiten de la base evaluable.",
    "categories": CATEGORIAS,
}

if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(DATA, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", OUT, "bytes", OUT.stat().st_size)
