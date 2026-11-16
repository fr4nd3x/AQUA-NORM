"""Punto de entrada para ejecutar AQUA NORM en desarrollo o producción."""
"""Priemro entrara a la carpeta backend para poder ejecutar"""
"""Ejecutar Con con la ruta de  run.py """

from __future__ import annotations

import os

import uvicorn

if __name__ == "__main__":
    reload = os.getenv("ENVIRONMENT", "development").lower() != "production"
    uvicorn.run(
        "app.main:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        reload=reload,
    )
