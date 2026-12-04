"""Controlled Docker Engine API sandbox provider (M07)."""

from __future__ import annotations

import json
import logging
import os
import socket
import time
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote

from nexttrace_agent.execution.models import SandboxOutcome, SandboxRequest
from nexttrace_agent.execution.registry import is_approved_image_ref

_DEFAULT_UNIX_SOCKET = "/var/run/docker.sock"
_DEFAULT_WINDOWS_PIPE = r"\\.\pipe\docker_engine"


class DockerTransportError(RuntimeError):
    """Raised when communicating with the local Docker Engine API fails."""


class DockerApiTransport(Protocol):
    """Minimal HTTP-over-local-socket/pipe transport for Docker Engine API."""

    def request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        timeout_seconds: float = 10.0,
    ) -> tuple[int, bytes]: ...


class LocalDockerApiTransport:
    """Stdlib HTTP/1.1 client over Unix socket (POSIX) or named pipe (Windows)."""

    def __init__(
        self,
        *,
        unix_socket_path: str = _DEFAULT_UNIX_SOCKET,
        windows_pipe_path: str = _DEFAULT_WINDOWS_PIPE,
    ) -> None:
        self._unix_socket_path = unix_socket_path
        self._windows_pipe_path = windows_pipe_path

    def endpoint_exists(self) -> bool:
        if os.name == "nt":
            return Path(self._windows_pipe_path).exists()
        return Path(self._unix_socket_path).exists()

    def request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        timeout_seconds: float = 10.0,
    ) -> tuple[int, bytes]:
        if not self.endpoint_exists():
            raise DockerTransportError("Docker Engine local endpoint does not exist.")

        body_bytes = json.dumps(json_body).encode("utf-8") if json_body is not None else b""
        headers = [
            f"{method} {path} HTTP/1.1",
            "Host: docker",
            "Connection: close",
            "Accept: application/json",
        ]
        if json_body is not None:
            headers.append("Content-Type: application/json")
            headers.append(f"Content-Length: {len(body_bytes)}")
        raw_req = ("\r\n".join(headers) + "\r\n\r\n").encode("ascii") + body_bytes

        raw_resp = (
            self._send_windows_pipe(raw_req)
            if os.name == "nt"
            else self._send_unix_socket(raw_req, timeout_seconds=timeout_seconds)
        )
        return self._parse_http_response(raw_resp)

    def _send_unix_socket(self, raw_req: bytes, *, timeout_seconds: float) -> bytes:
        sock_cls = getattr(socket, "AF_UNIX", None)
        if sock_cls is None:
            raise DockerTransportError("AF_UNIX sockets are unsupported on this platform.")
        with socket.socket(sock_cls, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout_seconds)
            sock.connect(self._unix_socket_path)
            sock.sendall(raw_req)
            chunks: list[bytes] = []
            while True:
                data = sock.recv(65_536)
                if not data:
                    break
                chunks.append(data)
        return b"".join(chunks)

    def _send_windows_pipe(self, raw_req: bytes) -> bytes:
        try:
            with open(self._windows_pipe_path, "r+b", buffering=0) as pipe:
                pipe.write(raw_req)
                chunks: list[bytes] = []
                while True:
                    chunk = pipe.read(65_536)
                    if not chunk:
                        break
                    chunks.append(chunk)
                return b"".join(chunks)
        except OSError as exc:
            raise DockerTransportError(
                f"Failed communicating with Docker named pipe: {exc}"
            ) from exc

    @staticmethod
    def _parse_http_response(raw: bytes) -> tuple[int, bytes]:
        sep = b"\r\n\r\n"
        idx = raw.find(sep)
        if idx == -1:
            raise DockerTransportError("Malformed HTTP response from Docker Engine.")
        head = raw[:idx].decode("latin-1")
        body = raw[idx + len(sep) :]
        status_line = head.splitlines()[0] if head.splitlines() else ""
        parts = status_line.split(" ", 2)
        if len(parts) < 2 or not parts[1].isdigit():
            raise DockerTransportError(f"Invalid Docker HTTP status line: {status_line!r}")
        status_code = int(parts[1])
        if "transfer-encoding: chunked" in head.lower():
            body = _decode_chunked(body)
        return status_code, body


def _decode_chunked(raw: bytes) -> bytes:
    out = bytearray()
    pos = 0
    while pos < len(raw):
        line_end = raw.find(b"\r\n", pos)
        if line_end == -1:
            break
        size_hex = raw[pos:line_end].split(b";", 1)[0].strip()
        size = int(size_hex, 16)
        pos = line_end + 2
        if size == 0:
            break
        out.extend(raw[pos : pos + size])
        pos += size + 2
    return bytes(out)


def _strip_docker_log_frames(raw: bytes) -> bytes:
    """Strip Docker multiplexed 8-byte stream headers when present."""
    if len(raw) < 8 or raw[0] not in (1, 2):
        return raw
    pos = 0
    out = bytearray()
    while pos + 8 <= len(raw) and raw[pos] in (0, 1, 2):
        frame_len = int.from_bytes(raw[pos + 4 : pos + 8], "big")
        pos += 8
        out.extend(raw[pos : pos + frame_len])
        pos += frame_len
    return bytes(out) if out else raw


def build_container_create_payload(request: SandboxRequest) -> dict[str, Any]:
    """Build the hardened Docker container configuration (zero host access)."""
    network_mode = "bridge" if request.requires_network else "none"
    return {
        "Image": request.image_ref,
        "Entrypoint": list(request.fixed_entrypoint),
        "Cmd": [json.dumps(request.validated_parameters)],
        "User": request.limits.user,
        "Env": [],
        "AttachStdout": True,
        "AttachStderr": True,
        "OpenStdin": False,
        "Tty": False,
        "NetworkDisabled": not request.requires_network,
        "Labels": {
            "nexttrace.managed": "true",
            "nexttrace.job_id": request.job_id,
            "nexttrace.capability_id": request.capability_id,
            "nexttrace.correlation_id": request.correlation_id,
        },
        "HostConfig": {
            "ReadonlyRootfs": True,
            "CapDrop": ["ALL"],
            "SecurityOpt": ["no-new-privileges:true"],
            "Privileged": False,
            "NetworkMode": network_mode,
            "Memory": request.limits.memory_bytes,
            "MemorySwap": request.limits.memory_bytes,
            "NanoCpus": request.limits.nano_cpus,
            "PidsLimit": request.limits.pids_limit,
            "Binds": [],
            "Mounts": [],
            "Devices": [],
            "Tmpfs": {
                "/tmp": (
                    f"rw,noexec,nosuid,nodev,size={request.limits.tmpfs_size_bytes}"
                )
            },
            "AutoRemove": False,
        },
    }


class DockerSandboxProvider:
    """Runs approved diagnostics in hardened, short-lived Docker containers."""

    def __init__(
        self,
        transport: DockerApiTransport | None = None,
        *,
        logger: logging.Logger | None = None,
    ) -> None:
        self._transport = transport or LocalDockerApiTransport()
        self._logger = logger or logging.getLogger("nexttrace_agent")

    @property
    def provider_name(self) -> str:
        return "docker"

    def is_available(self) -> bool:
        try:
            status_code, _ = self._transport.request("GET", "/_ping", timeout_seconds=2.0)
            return status_code == 200
        except DockerTransportError:
            return False

    def run_isolated(self, request: SandboxRequest) -> SandboxOutcome:
        started = time.monotonic()
        if not is_approved_image_ref(request.image_ref):
            return SandboxOutcome(
                status="rejected",
                sandbox_provider=self.provider_name,
                image_digest=None,
                duration_ms=0,
                error_code="UNAPPROVED_IMAGE_DIGEST",
                error_message="Diagnostic container image digest is not in the allowlist.",
            )

        digest = request.image_ref.rsplit("@", 1)[1]
        if not self.is_available():
            return SandboxOutcome(
                status="sandbox_unavailable",
                sandbox_provider=self.provider_name,
                image_digest=digest,
                duration_ms=0,
                error_code="SANDBOX_UNAVAILABLE",
                error_message="Docker Engine is unavailable on this workstation.",
            )

        # Verify image exists locally — never pull arbitrary images at runtime.
        encoded_ref = quote(request.image_ref, safe="")
        try:
            img_status, _ = self._transport.request(
                "GET", f"/images/{encoded_ref}/json", timeout_seconds=5.0
            )
        except DockerTransportError as exc:
            return SandboxOutcome(
                status="sandbox_unavailable",
                sandbox_provider=self.provider_name,
                image_digest=digest,
                duration_ms=0,
                error_code="SANDBOX_UNAVAILABLE",
                error_message=f"Unable to inspect local diagnostic image: {exc}",
            )

        if img_status != 200:
            return SandboxOutcome(
                status="sandbox_unavailable",
                sandbox_provider=self.provider_name,
                image_digest=digest,
                duration_ms=0,
                error_code="SANDBOX_IMAGE_MISSING",
                error_message="Approved diagnostic container image is not present locally.",
            )

        container_id: str | None = None
        cleanup_failed = False
        try:
            create_payload = build_container_create_payload(request)
            c_status, c_body = self._transport.request(
                "POST",
                "/containers/create",
                json_body=create_payload,
                timeout_seconds=10.0,
            )
            if c_status not in (200, 201):
                return SandboxOutcome(
                    status="failed",
                    sandbox_provider=self.provider_name,
                    image_digest=digest,
                    duration_ms=int((time.monotonic() - started) * 1000),
                    error_code="SANDBOX_CREATE_FAILED",
                    error_message=f"Container creation failed with HTTP {c_status}.",
                )
            container_id = str(json.loads(c_body.decode("utf-8"))["Id"])

            s_status, _ = self._transport.request(
                "POST",
                f"/containers/{container_id}/start",
                timeout_seconds=10.0,
            )
            if s_status not in (200, 204):
                return SandboxOutcome(
                    status="failed",
                    sandbox_provider=self.provider_name,
                    image_digest=digest,
                    duration_ms=int((time.monotonic() - started) * 1000),
                    error_code="SANDBOX_START_FAILED",
                    error_message=f"Container start failed with HTTP {s_status}.",
                )

            try:
                w_status, w_body = self._transport.request(
                    "POST",
                    f"/containers/{container_id}/wait",
                    timeout_seconds=float(request.limits.timeout_seconds) + 1.0,
                )
            except (DockerTransportError, TimeoutError):
                # Timeout or wait failure -> force kill and return TIMED_OUT
                try:
                    self._transport.request(
                        "POST",
                        f"/containers/{container_id}/kill",
                        timeout_seconds=5.0,
                    )
                except DockerTransportError:
                    self._logger.error(
                        "Failed to kill timed-out diagnostic container %s", container_id
                    )
                return SandboxOutcome(
                    status="timed_out",
                    sandbox_provider=self.provider_name,
                    image_digest=digest,
                    duration_ms=int((time.monotonic() - started) * 1000),
                    error_code="DIAGNOSTIC_TIMED_OUT",
                    error_message="Diagnostic container exceeded execution timeout.",
                )

            wait_data = json.loads(w_body.decode("utf-8")) if w_status == 200 else {}
            exit_code = int(wait_data.get("StatusCode", 1))

            _, log_raw = self._transport.request(
                "GET",
                f"/containers/{container_id}/logs?stdout=1&stderr=0",
                timeout_seconds=5.0,
            )
            clean_stdout = _strip_docker_log_frames(log_raw)[: request.limits.max_output_bytes]
            duration_ms = int((time.monotonic() - started) * 1000)

            if exit_code != 0:
                return SandboxOutcome(
                    status="failed",
                    sandbox_provider=self.provider_name,
                    image_digest=digest,
                    duration_ms=duration_ms,
                    error_code="DIAGNOSTIC_NONZERO_EXIT",
                    error_message=f"Diagnostic exited with code {exit_code}.",
                )

            parsed_output = json.loads(clean_stdout.decode("utf-8"))
            if not isinstance(parsed_output, dict):
                raise ValueError("Diagnostic container output must be a JSON object.")

            return SandboxOutcome(
                status="succeeded",
                sandbox_provider=self.provider_name,
                image_digest=digest,
                duration_ms=duration_ms,
                output=parsed_output,
            )
        except Exception as exc:
            return SandboxOutcome(
                status="failed",
                sandbox_provider=self.provider_name,
                image_digest=digest,
                duration_ms=int((time.monotonic() - started) * 1000),
                error_code="SANDBOX_EXECUTION_ERROR",
                error_message=f"Sandboxed diagnostic execution failed: {exc}",
            )
        finally:
            if container_id is not None:
                try:
                    rm_status, _ = self._transport.request(
                        "DELETE",
                        f"/containers/{container_id}?force=1&v=1",
                        timeout_seconds=5.0,
                    )
                    if rm_status not in (200, 204, 404):
                        cleanup_failed = True
                except DockerTransportError:
                    cleanup_failed = True
                if cleanup_failed:
                    self._logger.error(
                        "SECURITY_EVENT: Failed to clean up diagnostic container %s for job %s",
                        container_id,
                        request.job_id,
                    )
