# -*- coding: utf-8 -*-


def cell_text(value):
    """A spreadsheet cell as text: a whole number read as a float (an IDALU, a comment "7") without
    ".0", an empty cell as an empty string."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip() if value is not None else ''
