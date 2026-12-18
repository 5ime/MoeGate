"""创建 / 详情响应中的稳定 ``connection`` 摘要。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from config.settings import config as default_config


def _as_int(raw: Any) -> Optional[int]:
    if raw in (None, ""):
        return None
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return None


def _as_domains(raw: Any) -> List[str]:
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    return [str(item).strip() for item in raw if str(item).strip()]


def _parse_container_port(raw: str) -> tuple[str, str]:
    text = str(raw or "").strip()
    if "/" in text:
        port, protocol = text.split("/", 1)
        return port.strip(), (protocol.strip().lower() or "tcp")
    return text, "tcp"


def _normalize_ports(ports: Any) -> List[Dict[str, Any]]:
    if not isinstance(ports, dict):
        return []
    items = []
    for container_raw, host_raw in ports.items():
        container_port, protocol = _parse_container_port(str(container_raw))
        if not container_port:
            continue
        items.append({
            "container_port": container_port,
            "host_port": _as_int(host_raw),
            "protocol": protocol,
        })
    items.sort(key=lambda item: (item["protocol"], item["container_port"], item["host_port"] or 0))
    return items


def build_frp_access_url(proxy: Dict[str, Any], app_config=None) -> Optional[str]:
    """HTTP 域名 URL，或 ``server:remotePort``。"""
    if app_config is None:
        app_config = default_config
    if not isinstance(proxy, dict):
        return None

    domains = _as_domains(proxy.get("customDomains") or proxy.get("domains"))
    if domains:
        access = f"http://{domains[0]}"
        vhost = getattr(app_config, "FRP_VHOST_HTTP_PORT", None)
        if vhost and int(vhost) != 80:
            access += f":{int(vhost)}"
        return access

    remote_port = _as_int(proxy.get("remotePort", proxy.get("remote_port")))
    if remote_port is None:
        return None
    server_addr = str(getattr(app_config, "FRP_SERVER_ADDR", "") or "").strip()
    return f"{server_addr}:{remote_port}" if server_addr else str(remote_port)


def _normalize_frp_endpoints(frp_proxy_configs: Any, app_config) -> List[Dict[str, Any]]:
    if not isinstance(frp_proxy_configs, list):
        return []
    endpoints = []
    for proxy in frp_proxy_configs:
        if not isinstance(proxy, dict):
            continue
        domains = _as_domains(proxy.get("customDomains"))
        endpoints.append({
            "name": proxy.get("name"),
            "type": str(proxy.get("type") or "tcp").lower(),
            "access": build_frp_access_url(proxy, app_config),
            "remote_port": _as_int(proxy.get("remotePort")),
            "domains": domains,
        })
    return endpoints


def _resolve_expires_at(container_info: Dict[str, Any]) -> Optional[int]:
    expires = _as_int(container_info.get("expires_at"))
    if expires is not None:
        return expires

    container_id = container_info.get("container_id") or container_info.get("id")
    if not container_id:
        return None
    try:
        from utils.container_manager import get_container_manager

        return get_container_manager().get_expires_at(str(container_id))
    except Exception:
        return None


def build_connection_summary(container_info: Dict[str, Any], app_config=None) -> Dict[str, Any]:
    if app_config is None:
        app_config = default_config

    summary: Dict[str, Any] = {
        "ports": _normalize_ports(container_info.get("ports")),
        "expires_at": _resolve_expires_at(container_info),
        "frp": _normalize_frp_endpoints(container_info.get("frp_proxy_configs"), app_config),
    }
    for key in ("compose_service", "compose_project_id"):
        value = container_info.get(key)
        if value:
            summary[key] = value
    return summary


def attach_connection_summary(container_info: Dict[str, Any], app_config=None) -> Dict[str, Any]:
    if not isinstance(container_info, dict):
        return container_info
    container_info["connection"] = build_connection_summary(container_info, app_config)
    return container_info
