"""
Frist, nach der der letzte Messwert einer Station als veraltet gilt.

Gemessen am 2026-12-25 (3 Tage Betrieb, Median je Quelle): Kurz vor dem
naechsten Abruf sind Werte stuendlicher Quellen hoechstens 3,2 Stunden alt.
Sechs Stunden lassen Platz fuer einen ausgefallenen Abruf. Die EPA wird nur
alle sechs Stunden abgerufen und bekommt das Dreifache davon.
"""

from datetime import datetime, timedelta

FRIST_STANDARD = timedelta(hours=6)
FRIST_JE_QUELLE = {"epa_radnet": timedelta(hours=18)}


def frist(source_id: str) -> timedelta:
    return FRIST_JE_QUELLE.get(source_id, FRIST_STANDARD)


def ist_veraltet(source_id: str, zeit: datetime, jetzt: datetime) -> bool:
    return jetzt - zeit > frist(source_id)
