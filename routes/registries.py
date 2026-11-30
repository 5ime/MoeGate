"""Docker 私有仓库路由。"""
from flask import Blueprint, g

from core.route_helpers import handle_service_call
from middleware import log_request, rate_limit, require_api_key, validate_json
from services.registry import (
    create_docker_registry,
    delete_docker_registry,
    get_docker_registry,
    list_docker_registries,
    update_docker_registry,
)

bp = Blueprint("registries", __name__, url_prefix="/api/v1")


@bp.route("/registries", methods=["GET"])
@require_api_key
@log_request("获取仓库列表")
@rate_limit(max_per_min=60)
def get_registries():
    return handle_service_call(list_docker_registries, "获取仓库列表成功")


@bp.route("/registries/<registry_id>", methods=["GET"])
@require_api_key
@log_request("获取仓库详情")
@rate_limit(max_per_min=60)
def get_registry_detail(registry_id: str):
    return handle_service_call(get_docker_registry, "获取仓库详情成功", 200, registry_id)


@bp.route("/registries", methods=["POST"])
@require_api_key
@validate_json(required=["address"])
@log_request("创建仓库")
@rate_limit(max_per_min=20)
def create_registry_route():
    return handle_service_call(create_docker_registry, "仓库创建成功", 201, dict(g.json or {}))


@bp.route("/registries/<registry_id>", methods=["PUT"])
@require_api_key
@validate_json()
@log_request("更新仓库")
@rate_limit(max_per_min=20)
def update_registry_route(registry_id: str):
    return handle_service_call(update_docker_registry, "仓库更新成功", 200, registry_id, dict(g.json or {}))


@bp.route("/registries/<registry_id>", methods=["DELETE"])
@require_api_key
@log_request("删除仓库")
@rate_limit(max_per_min=20)
def delete_registry_route(registry_id: str):
    return handle_service_call(delete_docker_registry, "仓库删除成功", 200, registry_id)
