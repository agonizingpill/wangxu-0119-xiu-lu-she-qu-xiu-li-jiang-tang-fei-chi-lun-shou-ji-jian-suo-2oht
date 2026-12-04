"""Normalize accession marks and workshop search vocabularies."""
import re
import unicodedata

from runtime.errors import BusinessError


def code(value,label):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Z][A-Z0-9-]{2,38}",value):
        raise BusinessError(f"Invalid {label} mark",400)
    return value


def text(value,label,max_len=250):
    if not isinstance(value,str) or not value.strip() or len(value.strip())>max_len:
        raise BusinessError(f"Invalid {label}",400)
    return " ".join(value.split())


def whole(value,label,minimum,maximum):
    if type(value) is not int or not minimum<=value<=maximum:
        raise BusinessError(f"{label} is outside supported range",400)
    return value


def flag(value):
    if not isinstance(value,bool):
        raise BusinessError("Contact selection must be Boolean",400)
    return value


def terms(value):
    return tuple(dict.fromkeys(re.findall(r"[^\W_]+",unicodedata.normalize("NFKC",value).casefold())))


def one(cursor,label):
    row=cursor.fetchone()
    if row is None:
        raise BusinessError(f"Unknown {label}",404)
    return row
