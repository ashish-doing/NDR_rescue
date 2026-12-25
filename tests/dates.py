"""Tests that talk to the live clock must not ask for a Sunday. These return the next day we can book."""
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
EN = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
TE = ["సోమవారం", "మంగళవారం", "బుధవారం", "గురువారం", "శుక్రవారం", "శనివారం", "ఆదివారం"]


def _weekday():
    today = datetime.now(IST).date()
    for ahead in (1, 2, 3):
        if (today + timedelta(days=ahead)).weekday() != 6:
            return (today + timedelta(days=ahead)).weekday()


def en_day():
    return EN[_weekday()]


def te_day():
    return TE[_weekday()]
