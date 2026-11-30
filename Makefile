# MoeGate 开发命令（Windows 下请用 `python -m ...` 等价执行）
PY ?= python
PIP ?= $(PY) -m pip
PYTEST ?= $(PY) -m pytest
RUFF ?= $(PY) -m ruff
NPM ?= npm

.DEFAULT_GOAL := help

.PHONY: help install install-dev run test test-cov test-frontend lint lint-fix \
	build-webui check docker-build docker-run clean

help: ## 显示可用命令
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

install: ## 安装运行时依赖
	$(PIP) install -r requirements.txt

install-dev: ## 安装运行时 + 开发依赖
	$(PIP) install -r requirements.txt -r requirements-dev.txt
	cd frontend && $(NPM) ci

run: ## 本地启动（默认 8080）
	$(PY) app.py

test: ## 运行后端测试
	$(PYTEST) -q

test-cov: ## 运行测试并生成覆盖率报告
	$(PYTEST) --cov --cov-report=term-missing

test-frontend: ## 运行前端纯函数测试
	cd frontend && $(NPM) test

lint: ## 静态检查（ruff + bandit）
	$(RUFF) check app.py config core infra middleware routes services utils tests
	$(PY) -m bandit -r app.py core config middleware routes services utils -ll -q -b .bandit_baseline.json

lint-fix: ## 自动修复 ruff 可修复项
	$(RUFF) check --fix app.py config core infra middleware routes services utils tests

check: lint test test-frontend ## 提交前的完整检查

build-webui: ## 构建前端并写入 static/
	cd frontend && $(NPM) run build

docker-build: ## 构建镜像
	docker build -t moegate:latest .

docker-run: ## 使用 .env 启动（需先准备 .env）
	docker compose up -d --build

clean: ## 清理构建与测试缓存
	rm -rf .pytest_cache .ruff_cache htmlcov .coverage frontend/dist
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
