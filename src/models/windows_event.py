from typing import Optional

from src.models.base_event import BaseEvent


# Windows Security event codes surfaced in BOTSv2
FAILED_LOGON = 4625
SUCCESSFUL_LOGON = 4624
EXPLICIT_CRED_LOGON = 4648
PRIVILEGE_USE = 4672
PROCESS_CREATE = 4688
USER_ACCOUNT_CREATED = 4720
GROUP_MEMBER_ADDED = 4732


class WindowsEvent(BaseEvent):
    """Windows Event Log event (Security, System, or Application channel)."""

    event_code: int = 0
    account_name: str = ""
    target_domain: str = ""
    src_ip: str = ""
    logon_type: int = 0
    workstation_name: str = ""
    # NTSTATUS hex code for logon failure reason (e.g. "0xC000006D")
    status: str = ""
    failure_reason: str = ""
    # For process creation (4688)
    process_name: str = ""
    command_line: str = ""
    parent_process_name: str = ""

    @property
    def is_failed_logon(self) -> bool:
        return self.event_code == FAILED_LOGON

    @property
    def is_successful_logon(self) -> bool:
        return self.event_code == SUCCESSFUL_LOGON

    @property
    def is_network_logon(self) -> bool:
        return self.logon_type == 3

    @property
    def is_rdp_logon(self) -> bool:
        return self.logon_type == 10
