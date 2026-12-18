export const API_PREFIX = '/api/v1';
const CSRF_COOKIE_NAME = 'moegate_csrf';
const CSRF_HEADER_NAME = 'X-CSRF-Token';

export function getApiBase() {
  const stored = localStorage.getItem('apiBase');
  return (stored && stored.trim()) || getConfiguredDefaultApiBase() || window.location.origin;
}

function getConfiguredDefaultApiBase() {
  const envBase = String(import.meta.env?.VITE_API_BASE || '').trim();
  if (!envBase) return '';
  return envBase.replace(/\/+$/, '');
}

export function setApiBase(base) {
  const value = String(base || '').trim();
  if (!value) {
    localStorage.removeItem('apiBase');
    return '';
  }
  if (!/^https?:\/\//i.test(value)) {
    throw new Error('API Base 必须以 http:// 或 https:// 开头');
  }
  const normalized = value.replace(/\/+$/, '');
  localStorage.setItem('apiBase', normalized);
  return normalized;
}

export function getCsrfToken() {
  if (typeof document === 'undefined') return '';
  const prefix = `${CSRF_COOKIE_NAME}=`;
  return document.cookie
    .split(';')
    .map((part) => part.trim())
    .filter((part) => part.startsWith(prefix))
    .map((part) => decodeURIComponent(part.slice(prefix.length)))[0] || '';
}

export function getAuthHeaders({ includeCsrf = true } = {}) {
  const headers = {};
  if (includeCsrf) {
    const csrf = getCsrfToken();
    if (csrf) headers[CSRF_HEADER_NAME] = csrf;
  }
  return headers;
}

let unauthorizedHandler = null;

export function onUnauthorized(handler) {
  unauthorizedHandler = handler;
}

function isAuthSessionInvalid(response, data) {
  if (response?.status === 401) return true;
  // 认证失败封禁在校验凭据前就返回 429，需与 401 一样清会话并弹出登录页
  if (response?.status === 429) {
    const msg = String(data?.msg || data?.message || '');
    return msg.includes('认证失败次数过多');
  }
  return false;
}

function notifyUnauthorized(response, data) {
  if (isAuthSessionInvalid(response, data) && typeof unauthorizedHandler === 'function') {
    unauthorizedHandler();
  }
}

async function parseJsonResponse(response) {
  const text = await response.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = {};
  }
  if (!response.ok) {
    notifyUnauthorized(response, data);
    const msg = normalizeApiErrorMessage(data?.msg || data?.message || `HTTP ${response.status}`);
    throw new Error(msg);
  }
  return data;
}

export async function checkSession() {
  const response = await fetch(`${getApiBase()}${API_PREFIX}/auth/session`, {
    credentials: 'include',
  });
  return parseJsonResponse(response);
}

export async function loginWithCookie(apiKey) {
  const response = await fetch(`${getApiBase()}${API_PREFIX}/auth/login`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ api_key: apiKey }),
  });
  return parseJsonResponse(response);
}

export async function exchangeLoginTicket(ticket) {
  const response = await fetch(`${getApiBase()}${API_PREFIX}/auth/exchange-ticket`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ticket }),
  });
  return parseJsonResponse(response);
}

export async function issueLoginTicket({ ttlSec, panelBase } = {}) {
  const body = {};
  if (ttlSec != null) body.ttl_sec = Number(ttlSec);
  if (panelBase) body.panel_base = String(panelBase);
  return apiRequest('/auth/login-ticket', { method: 'POST', body });
}

export async function logoutSession() {
  const response = await fetch(`${getApiBase()}${API_PREFIX}/auth/logout`, {
    method: 'POST',
    credentials: 'include',
    headers: getAuthHeaders(),
  });
  return parseJsonResponse(response);
}

export async function logoutAllSessions() {
  return apiRequest('/auth/logout-all', { method: 'POST', body: {} });
}

export async function changeApiKeyPassword({ currentApiKey, newApiKey }) {
  return apiRequest('/auth/change-password', {
    method: 'POST',
    body: { current_api_key: currentApiKey, new_api_key: newApiKey },
  });
}

export async function listBuildPaths(path = '', q = '') {
  const params = new URLSearchParams();
  if (path) params.set('path', path);
  if (q) params.set('q', q);
  const query = params.toString() ? `?${params.toString()}` : '';
  return apiRequest(`/paths${query}`);
}

function normalizeApiErrorMessage(message) {
  const text = String(message || '').trim();
  if (!text) return '';

  const lowered = text.toLowerCase();
  if (
    lowered.includes('all predefined address pools have been fully subnetted')
    || lowered.includes('could not find an available, non-overlapping ipv4 address pool')
  ) {
    return 'Docker 网络地址池已耗尽，请删除未使用的 Compose 项目或清理无用网络后重试';
  }

  return text;
}

export async function apiRequest(endpoint, { method = 'GET', body = null, timeoutMs = 15000 } = {}) {
  const headers = { 'Content-Type': 'application/json', ...getAuthHeaders() };

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`${getApiBase()}${API_PREFIX}${endpoint}`, {
      method,
      headers,
      credentials: 'include',
      signal: controller.signal,
      body: body && method !== 'GET' ? JSON.stringify(body) : null,
    });

    const text = await response.text();
    let data = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      data = {};
    }

    if (!response.ok) {
      notifyUnauthorized(response, data);
      const msg = normalizeApiErrorMessage(data?.msg || data?.message || `HTTP ${response.status}`);
      throw new Error(msg);
    }

    return data;
  } catch (error) {
    if (error?.name === 'AbortError') {
      throw new Error('请求超时，请稍后重试');
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

function parseSseBlock(block) {
  const text = String(block || '');
  if (!text.trim()) return null;
  let type = 'log';
  const dataLines = [];
  for (const line of text.split('\n')) {
    if (line.startsWith('event:')) type = line.slice(6).trim();
    else if (line.startsWith('data:')) dataLines.push(line.slice(5).replace(/^ /, ''));
  }
  return { type, data: dataLines.join('\n') };
}

/**
 * 统一消费服务端 SSE（构建日志、镜像拉取、日志跟随都用它）。
 *
 * 之前三处各自实现了一遍「拼 URL + 带 CSRF + 拆 event/data + 归一化错误」，
 * 解析细节还不太一样（`event: ` 与 `event:` 的兼容、末块残留、401 处理）。
 * 这里只负责把事件交出去，业务判断留在调用方。
 *
 * @param {string} path 形如 `/containers/stream`，自动补 API 前缀
 * @param {(event: {type: string, data: string}) => void} onEvent 每个事件回调
 */
export async function streamSSE(path, {
  method = 'GET',
  body = undefined,
  signal = undefined,
  includeCsrf = true,
  onEvent = null,
} = {}) {
  const headers = getAuthHeaders({ includeCsrf });
  if (body !== undefined) headers['Content-Type'] = 'application/json';

  const response = await fetch(`${getApiBase()}${API_PREFIX}${path}`, {
    method,
    headers,
    credentials: 'include',
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  });

  if (!response.ok) {
    const text = await response.text();
    let data = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      data = {};
    }
    notifyUnauthorized(response, data);
    throw new Error(normalizeApiErrorMessage(data?.msg || `HTTP ${response.status}`));
  }
  if (!response.body) {
    throw new Error('当前浏览器不支持流式响应');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  const emitBlock = (block) => {
    const event = parseSseBlock(block);
    if (event && typeof onEvent === 'function') onEvent(event);
  };

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split('\n\n');
      buffer = parts.pop() || '';
      for (const part of parts) emitBlock(part);
    }
    // 最后一块可能没有以 \n\n 结尾（流被提前关闭）
    if (buffer.trim()) emitBlock(buffer);
  } finally {
    // 调用方 abort 时也要把 reader 放掉，否则连接会挂到超时
    try {
      reader.releaseLock();
    } catch {
      /* 已释放 */
    }
  }
}
