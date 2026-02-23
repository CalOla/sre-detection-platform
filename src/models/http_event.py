from src.models.base_event import BaseEvent


class HttpEvent(BaseEvent):
    """HTTP event from stream:http or IIS logs."""

    url: str = ""
    uri_stem: str = ""
    method: str = ""
    status: int = 0
    src_ip: str = ""
    dest_ip: str = ""
    dest_port: int = 80
    user_agent: str = ""
    referer: str = ""
    bytes_in: int = 0
    bytes_out: int = 0
    content_type: str = ""
    # IIS-specific
    username: str = ""
    time_taken_ms: int = 0

    @property
    def is_unauthorized(self) -> bool:
        return self.status == 401

    @property
    def is_forbidden(self) -> bool:
        return self.status == 403

    @property
    def is_server_error(self) -> bool:
        return self.status >= 500
