"""Consigliere di studio: risponde su come studiare, a partire da studi scientifici."""

from fastapi import APIRouter

router = APIRouter(prefix="/api")

TABELLE = []
