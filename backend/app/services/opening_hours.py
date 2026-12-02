"""
Dit si un service d'un établissement est ouvert à un moment donné.
Même logique que la fonction is_open() du script 22.
"""
import sqlite3
from datetime import datetime

DAYS = {1: "lundi", 2: "mardi", 3: "mercredi", 4: "jeudi",
        5: "vendredi", 6: "samedi", 7: "dimanche"}


def is_open(connection: sqlite3.Connection, establishment_id: int,
            service_code: str, moment: datetime) -> dict:
    """Renvoie {"open": bool, "reason": str, "hours": [...]}."""
    # 1. Service assuré 24h/24 (urgences, accouchement...) ?
    if connection.execute(
            "SELECT 1 FROM v_establishment_services_24h WHERE establishment_id = ? AND service_code = ?",
            (establishment_id, service_code)).fetchone():
        return {"open": True, "reason": "service assuré 24h/24", "hours": ["24h/24"]}

    # 2. Horaires du jour (ceux de l'établissement, sinon ceux de sa catégorie)
    day = moment.isoweekday()
    hhmm = moment.strftime("%H:%M")
    slots = connection.execute("""
        SELECT open_time, close_time FROM v_establishment_hours
        WHERE establishment_id = ? AND day_of_week = ? ORDER BY open_time
    """, (establishment_id, day)).fetchall()
    if not slots:
        return {"open": False, "reason": f"fermé le {DAYS[day]}", "hours": []}

    # 3. Période spéciale (ex. Ramadan) : mêmes jours, autres heures
    today = moment.date().isoformat()
    special = connection.execute("""
        SELECT label, open_time, close_time FROM special_hours_periods
        WHERE start_date <= ? AND end_date >= ? ORDER BY start_date DESC LIMIT 1
    """, (today, today)).fetchone()
    if special:
        slots = [(special["open_time"], special["close_time"])]

    hours = [f"{o}-{c}" for o, c in slots]
    for open_time, close_time in slots:
        if open_time <= hhmm < close_time:
            label = f" (horaires {special['label']})" if special else ""
            return {"open": True, "reason": f"ouvert{label}", "hours": hours}
    return {"open": False, "reason": "en dehors des horaires", "hours": hours}