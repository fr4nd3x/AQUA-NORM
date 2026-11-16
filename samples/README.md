# Archivos de ejemplo

Estos archivos contienen datos ficticios para probar la carga y la comparación
normativa de AQUA NORM. No corresponden a una muestra real.

| Archivo | Formato | Uso |
|---|---|---|
| `informe_laboratorio.csv` | CSV | Carga directa y edición de la vista previa. |
| `informe_laboratorio.xlsx` | Excel | Carga de un informe con metadatos y tabla de resultados. |
| `informe_laboratorio.pdf` | PDF con texto seleccionable | Prueba de extracción de tablas y texto. |

Los tres archivos contienen los mismos 12 resultados:

- pH 7.4
- Turbiedad 8.0 UNT
- Color verdadero 12 UCV
- Nitratos 12.0 mg/L
- Nitritos 0.05 mg/L
- Amonio 0.30 mg/L
- Plomo 0.050 mg/L
- Arsénico 0.020 mg/L
- Cadmio 0.004 mg/L
- Mercurio 0.002 mg/L
- Escherichia coli 0 NMP/100 mL
- Coliformes totales 0 NMP/100 mL

Algunos valores superan los límites del D.S. 031-2010-SA para agua de consumo
humano (por ejemplo, turbiedad, plomo y arsénico), de modo que la comparación
produce una mezcla de resultados `CUMPLE` y `NO CUMPLE`.

## Regenerar los archivos

Desde la carpeta `backend/`:

```powershell
..\.venv\Scripts\python.exe tools\build_samples.py
```

El script usa `openpyxl` y `reportlab`, ya incluidos en `requirements.txt`.
