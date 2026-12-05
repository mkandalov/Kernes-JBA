"""Operational diagnostic, mutating, and reporting tools."""

from .files import find_external_deps, read_code, read_config
from .git_ops import git_history
from .logs import read_logs
from .mutating import propose_patch, run_command
from .reports import draft_incident_report
from .status import power_status, service_status, system_resources

__all__ = [
    "service_status",
    "system_resources",
    "power_status",
    "read_logs",
    "git_history",
    "read_code",
    "read_config",
    "find_external_deps",
    "propose_patch",
    "run_command",
    "draft_incident_report",
]
