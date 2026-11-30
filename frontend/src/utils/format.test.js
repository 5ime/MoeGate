import assert from 'node:assert/strict';
import test from 'node:test';

import { buildRuntimeFields, formatBytes, formatContainerId, formatRelativeTime, formatUptime } from './format.js';

test('formatUptime 覆盖秒/分/小时/天与空值', () => {
  assert.equal(formatUptime(0), '-');
  assert.equal(formatUptime(null), '-');
  assert.equal(formatUptime(45), '45 秒');
  assert.equal(formatUptime(90), '1 分');
  assert.equal(formatUptime(3700), '1 小时 1 分');
  assert.equal(formatUptime(90000), '1 天 1 小时');
});

test('formatRelativeTime 按时间差切换文案', () => {
  const now = 1_700_000_000_000;
  assert.equal(formatRelativeTime(0, now), '尚未刷新');
  assert.equal(formatRelativeTime(now - 1000, now), '刚刚更新');
  assert.equal(formatRelativeTime(now - 30_000, now), '30 秒前更新');
  assert.equal(formatRelativeTime(now - 5 * 60_000, now), '5 分钟前更新');
  assert.equal(formatRelativeTime(now - 2 * 3600_000, now), '2 小时前更新');
});

test('formatContainerId 只截断超长 ID', () => {
  assert.equal(formatContainerId(''), '-');
  assert.equal(formatContainerId('abc'), 'abc');
  const longId = '1234567890abcdef1234567890abcdef';
  assert.equal(formatContainerId(longId), '1234567890ab...567890abcdef');
});

test('formatBytes 按 1024 进位并保留有效位', () => {
  assert.equal(formatBytes(0), '0 B');
  assert.equal(formatBytes(999), '999 B');
  assert.equal(formatBytes(1024), '1.0 KB');
  assert.equal(formatBytes(1536), '1.5 KB');
  assert.equal(formatBytes(150 * 1024 * 1024), '150 MB');
  assert.equal(formatBytes(2 * 1024 ** 3), '2.0 GB');
  assert.equal(formatBytes(-5), '0 B');
});

test('buildRuntimeFields 只转换运行中的采样', () => {
  assert.equal(buildRuntimeFields(null), null);
  assert.equal(buildRuntimeFields({ running: false }), null);
  const fields = buildRuntimeFields({
    running: true,
    cpu_percent: 12.345,
    memory_percent: 14.65,
    memory_usage: 1536,
    memory_limit: 1024 * 1024,
    network_rx: 2048,
    network_tx: 1024,
    block_read: 0,
    block_write: 8192,
    pids: 7,
  });
  assert.equal(fields.cpu_percent, '12.35%');
  assert.equal(fields.memory_percent, '14.7%');
  assert.equal(fields.memory_usage, '1.5 KB / 1.0 MB');
  assert.equal(fields.network_io, '↓ 2.0 KB · ↑ 1.0 KB');
  assert.equal(fields.pids, 7);
});
