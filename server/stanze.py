"""Stanze di studio in diretta: ruoli, turni, lavagna, timer e chiamata."""

from fastapi import APIRouter

router = APIRouter(prefix="/api")

TABELLE = []
