"""Assistente appunti: domande con pagina citata, mappe, schemi, flashcard e quiz."""

from fastapi import APIRouter

router = APIRouter(prefix="/api")

TABELLE = []
