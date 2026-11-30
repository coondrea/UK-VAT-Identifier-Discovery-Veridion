"""Local checksum test for UK VAT registration numbers (VRNs).

A standard UK VRN has 9 digits: 7 body digits + 2 check digits.
Multiply the 7 body digits by the weights 8, 7, 6, 5, 4, 3, 2 and add the
2 check digits (read as one number). HMRC uses two schemes:
  - "mod 97":    the total is divisible by 97
  - "mod 9755":  the total + 55 is divisible by 97 (newer numbers)
A 12-digit VRN is a 9-digit VRN followed by a 3-digit branch code,
so only the first 9 digits are checked.
"""

WEIGHTS = [8, 7, 6, 5, 4, 3, 2]


def clean_vrn(raw):
    """Strip spaces and an optional 'GB' prefix. Return digits only."""
    text = raw.upper().replace(" ", "")
    if text.startswith("GB"):
        text = text[2:]
    return text


def passes_checksum(raw):
    """Return True if the VRN has a valid UK checksum (either scheme)."""
    vrn = clean_vrn(raw)
    if not vrn.isdigit() or len(vrn) not in (9, 12):
        return False
    body = [int(d) for d in vrn[:7]]
    check = int(vrn[7:9])
    total = sum(d * w for d, w in zip(body, WEIGHTS)) + check
    return total % 97 == 0 or (total + 55) % 97 == 0


if __name__ == "__main__":
    import sys
    for arg in sys.argv[1:]:
        print(arg, passes_checksum(arg))
