"""Melorin backup & restore engine (docs/designs/backup-restore-v1.md).

Imports only ``melorin.core``, ``melorin.kernel`` and ``melorin.domain``; it is used by ``melorin.worker`` (nightly and on-demand
backups), ``melorin.modules.admin`` (status, download, run-now) and the ``python -m melorin.backup`` command line.
"""
