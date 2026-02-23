from src.models.base_event import BaseEvent

# Sysmon Event IDs relevant to attack detection
PROCESS_CREATE = 1
NETWORK_CONNECT = 3
IMAGE_LOADED = 7
FILE_CREATED = 11
REG_VALUE_SET = 13


class SysmonEvent(BaseEvent):
    """Windows Sysmon operational event."""

    event_id: int = 0
    # EID 1: process creation
    image: str = ""
    command_line: str = ""
    parent_image: str = ""
    parent_command_line: str = ""
    user: str = ""
    process_guid: str = ""
    hashes: str = ""
    # EID 3: network connection
    destination_ip: str = ""
    destination_port: int = 0
    destination_hostname: str = ""
    initiated: bool = False
    protocol: str = ""
    # EID 7: image load
    image_loaded: str = ""
    signed: bool = False
    signature: str = ""
    # EID 11: file create
    target_filename: str = ""
    # EID 13: registry value set
    target_object: str = ""
    details: str = ""

    @property
    def is_process_create(self) -> bool:
        return self.event_id == PROCESS_CREATE

    @property
    def is_network_connect(self) -> bool:
        return self.event_id == NETWORK_CONNECT

    @property
    def is_file_create(self) -> bool:
        return self.event_id == FILE_CREATED

    @property
    def uses_encoded_command(self) -> bool:
        cl = self.command_line.lower()
        return any(flag in cl for flag in (" -encodedcommand ", " -enc ", " -ec "))
