import sys

if sys.version_info < (3, 12):  # fail with a clear message instead of an ImportError on StrEnum (audit V-02)
    raise RuntimeError("Melorin requires Python 3.12+ (found %s)" % sys.version.split()[0])

# Single source of truth for the release version (PRE-010). Everything else (pyproject.toml, the web packages, the
# OpenAPI snapshot, the release tag) is checked against this value by scripts/check_version.py in CI.
__version__ = "1.0.0"
