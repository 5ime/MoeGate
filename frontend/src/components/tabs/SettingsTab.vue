<script setup>
import { ref } from 'vue';
import ConfirmModal from '../ConfirmModal.vue';
import SectionCard from '../ui/SectionCard.vue';
import SettingsSaveBar from '../ui/SettingsSaveBar.vue';
import SettingsSummaryRow from '../ui/SettingsSummaryRow.vue';
import { useSettingsTab } from '../../composables/useSettingsTab';

const {
  loading,
  exporting,
  importing,
  quotaSaving,
  defaultsSaving,
  trafficSaving,
  composeSaving,
  securitySaving,
  partialFailure,
  quota,
  quotaDirty,
  defaults,
  defaultsDirty,
  traffic,
  trafficDirty,
  compose,
  composeDirty,
  security,
  securityDirty,
  loginTicket,
  webhookSet,
  webhookMasked,
  webhookTimeout,
  allowedIpCount,
  registryCount,
  updatedAtText,
  imageSource,
  networking,
  trafficStorageReady,
  statusError,
  confirmModal,
  onConfirm,
  onCancelConfirm,
  loadAll,
  saveQuota,
  markQuotaDirty,
  saveDefaults,
  markDefaultsDirty,
  saveTraffic,
  markTrafficDirty,
  saveCompose,
  markComposeDirty,
  saveSecurity,
  markSecurityDirty,
  openImageSource,
  openNetworking,
  openAlerts,
  confirmSignOutAll,
  issueLoginTicket,
  copyLoginTicket,
  exportSettings,
  importSettingsFile,
} = useSettingsTab();

const importInput = ref(null);

function pickImportFile() {
  importInput.value?.click();
}

async function onImportFile(event) {
  const file = event.target?.files?.[0];
  if (file) {
    await importSettingsFile(file);
  }
  if (event.target) {
    event.target.value = '';
  }
}

const fieldClass = 'mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 outline-none transition focus:border-slate-400 disabled:cursor-not-allowed disabled:opacity-55';
const labelClass = 'block text-xs font-medium text-slate-600';
const ghostBtnClass = 'inline-flex h-8 items-center justify-center rounded-[10px] border border-slate-200 bg-white px-3 text-xs font-medium text-slate-900 transition hover:border-[#d2d5dc] hover:bg-[#fbfbfc] active:translate-y-[0.5px] disabled:cursor-not-allowed disabled:opacity-55';
</script>

<template>
  <section class="space-y-5">
    <div class="rounded-xl border border-slate-200 p-5 md:p-6">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p class="text-[12px] font-medium uppercase tracking-wider text-slate-500">配置中心</p>
          <h2 class="mt-1 text-[24px] font-semibold leading-tight tracking-tight text-slate-900">运行配置与安全</h2>
        </div>
        <div class="flex items-center gap-2">
          <span class="hidden text-[11px] text-slate-500 sm:inline">{{ updatedAtText }}</span>
          <input
            ref="importInput"
            type="file"
            accept="application/json,.json"
            class="hidden"
            @change="onImportFile"
          />
          <button
            id="exportSettingsBtn"
            type="button"
            :class="ghostBtnClass"
            :disabled="exporting || loading"
            @click="exportSettings"
          >{{ exporting ? '导出中...' : '导出' }}</button>
          <button
            id="importSettingsBtn"
            type="button"
            :class="ghostBtnClass"
            :disabled="importing || loading"
            @click="pickImportFile"
          >{{ importing ? '导入中...' : '导入' }}</button>
          <button
            id="refreshSettingsBtn"
            class="inline-flex h-8 items-center justify-center rounded-[10px] border border-slate-900 bg-slate-900 px-3 text-xs font-medium text-white transition hover:border-slate-700 hover:bg-slate-700 active:translate-y-[0.5px] disabled:cursor-not-allowed disabled:opacity-55"
            :disabled="loading"
            @click="loadAll()"
          >{{ loading ? '刷新中...' : '刷新' }}</button>
        </div>
      </div>

      <div
        v-if="partialFailure || statusError"
        class="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-[13px] text-amber-900"
        role="status"
      >
        <span v-if="statusError">服务状态读取失败：{{ statusError }}</span>
        <span v-else>部分配置读取失败，展示内容可能不是最新值。</span>
      </div>
    </div>

    <div class="columns-1 gap-5 md:columns-2 [column-gap:1.25rem]">
      <!-- 容器 -->
      <SectionCard class="mb-5 break-inside-avoid p-5 shadow-sm">
        <template #header>
          <div class="w-full border-b border-slate-100 pb-3">
            <h3 class="text-base font-semibold tracking-tight text-slate-900">容器</h3>
            <p class="mt-1 text-xs leading-5 text-slate-500">默认参数与配额，只影响之后新建的容器。</p>
          </div>
        </template>

        <p class="mb-2 text-[11px] font-medium uppercase tracking-wider text-slate-400">默认值</p>
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label :class="labelClass" for="defaultsMaxTime">最大时长（秒）</label>
            <input id="defaultsMaxTime" v-model="defaults.maxTime" type="number" min="1" :disabled="defaultsSaving" :class="fieldClass" @input="markDefaultsDirty" />
          </div>
          <div>
            <label :class="labelClass" for="defaultsMemoryLimit">内存</label>
            <input id="defaultsMemoryLimit" v-model="defaults.memoryLimit" type="text" placeholder="512m / 2g" :disabled="defaultsSaving" :class="fieldClass" @input="markDefaultsDirty" />
          </div>
          <div>
            <label :class="labelClass" for="defaultsMinPort">起始端口</label>
            <input id="defaultsMinPort" v-model="defaults.minPort" type="number" min="1024" :disabled="defaultsSaving" :class="fieldClass" @input="markDefaultsDirty" />
          </div>
          <div>
            <label :class="labelClass" for="defaultsMaxPort">结束端口</label>
            <input id="defaultsMaxPort" v-model="defaults.maxPort" type="number" max="65535" :disabled="defaultsSaving" :class="fieldClass" @input="markDefaultsDirty" />
          </div>
          <div>
            <label :class="labelClass" for="defaultsCpuLimit">CPU（核）</label>
            <input id="defaultsCpuLimit" v-model="defaults.cpuLimit" type="text" placeholder="留空不限制" :disabled="defaultsSaving" :class="fieldClass" @input="markDefaultsDirty" />
          </div>
          <div>
            <label :class="labelClass" for="defaultsCpuShares">CPU Shares</label>
            <input id="defaultsCpuShares" v-model="defaults.cpuShares" type="number" min="0" :disabled="defaultsSaving" :class="fieldClass" @input="markDefaultsDirty" />
          </div>
        </div>
        <SettingsSaveBar :dirty="defaultsDirty" hint="已运行容器不受影响" :saving="defaultsSaving" :disabled="loading" label="保存默认值" @save="saveDefaults" />

        <div class="my-4 border-t border-slate-100"></div>
        <p class="mb-2 text-[11px] font-medium uppercase tracking-wider text-slate-400">配额</p>
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label :class="labelClass" for="settingsMaxContainers">最大容器数</label>
            <input id="settingsMaxContainers" v-model="quota.maxContainers" type="number" min="1" :disabled="quotaSaving" :class="fieldClass" @input="markQuotaDirty" />
          </div>
          <div>
            <label :class="labelClass" for="settingsMaxRenewTimes">最大续期次数</label>
            <input id="settingsMaxRenewTimes" v-model="quota.maxRenewTimes" type="number" min="0" :disabled="quotaSaving" :class="fieldClass" @input="markQuotaDirty" />
          </div>
        </div>
        <SettingsSaveBar :dirty="quotaDirty" hint="受 LOCK_RUNTIME_QUOTA_TO_BOOT 上限约束" :saving="quotaSaving" :disabled="loading" label="保存配额" @save="saveQuota" />
      </SectionCard>

      <!-- 流量取证 -->
      <SectionCard class="mb-5 break-inside-avoid p-5 shadow-sm">
        <template #header>
          <div class="w-full border-b border-slate-100 pb-3">
            <h3 class="text-base font-semibold tracking-tight text-slate-900">流量取证</h3>
            <p class="mt-1 text-xs leading-5 text-slate-500">落盘卷/目录须在 .env 配置；仅影响新建靶机。</p>
          </div>
        </template>

        <div v-if="!trafficStorageReady" class="mb-3 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-[12px] text-amber-900">
          未配置 TRAFFIC_CAPTURE_VOLUME / HOST_DIR，无法开启。
        </div>

        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label class="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2 text-sm text-slate-800">
            <input v-model="traffic.enabled" type="checkbox" class="rounded border-slate-300" :disabled="trafficSaving || !trafficStorageReady" @change="markTrafficDirty" />
            启用能力
          </label>
          <label class="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2 text-sm text-slate-800">
            <input v-model="traffic.defaultCapture" type="checkbox" class="rounded border-slate-300" :disabled="trafficSaving" @change="markTrafficDirty" />
            新建默认抓包
          </label>
          <div>
            <label :class="labelClass">保留（小时）</label>
            <input v-model="traffic.retentionHours" type="number" min="0" :disabled="trafficSaving" :class="fieldClass" @input="markTrafficDirty" />
          </div>
          <div>
            <label :class="labelClass">配额（MB）</label>
            <input v-model="traffic.quotaMb" type="number" min="0" :disabled="trafficSaving" :class="fieldClass" @input="markTrafficDirty" />
          </div>
          <div class="sm:col-span-2">
            <label :class="labelClass">BPF 过滤</label>
            <input v-model="traffic.filter" type="text" placeholder="留空=全部，如 not port 22" :disabled="trafficSaving" :class="[fieldClass, 'font-mono']" @input="markTrafficDirty" />
          </div>
        </div>

        <details class="mt-3 rounded-xl border border-slate-100 bg-slate-50/60 px-3 py-2">
          <summary class="cursor-pointer text-xs font-medium text-slate-600">高级：轮转与文件数</summary>
          <div class="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label :class="labelClass">轮转大小（MB）</label>
              <input v-model="traffic.rotateMb" type="number" min="1" :disabled="trafficSaving" :class="fieldClass" @input="markTrafficDirty" />
            </div>
            <div>
              <label :class="labelClass">最大文件数</label>
              <input v-model="traffic.maxFiles" type="number" min="1" :disabled="trafficSaving" :class="fieldClass" @input="markTrafficDirty" />
            </div>
          </div>
        </details>

        <SettingsSaveBar :dirty="trafficDirty" hint="0 = 不自动清理 / 不限配额" :saving="trafficSaving" :disabled="loading" label="保存" @save="saveTraffic" />
      </SectionCard>

      <!-- 策略与限流 -->
      <SectionCard class="mb-5 break-inside-avoid p-5 shadow-sm">
        <template #header>
          <div class="w-full border-b border-slate-100 pb-3">
            <h3 class="text-base font-semibold tracking-tight text-slate-900">策略与限流</h3>
            <p class="mt-1 text-xs leading-5 text-slate-500">Compose 安全策略，以及接口限流与会话寿命。</p>
          </div>
        </template>

        <p class="mb-2 text-[11px] font-medium uppercase tracking-wider text-slate-400">Compose</p>
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label :class="labelClass">策略</label>
            <select v-model="compose.policy" :disabled="composeSaving" :class="fieldClass" @change="markComposeDirty">
              <option value="ctf">ctf（允许高危）</option>
              <option value="strict">strict（拒绝高危）</option>
            </select>
          </div>
          <div>
            <label :class="labelClass">未知字段</label>
            <select v-model="compose.unsupported" :disabled="composeSaving" :class="fieldClass" @change="markComposeDirty">
              <option value="warn">warn</option>
              <option value="error">error</option>
            </select>
          </div>
        </div>
        <SettingsSaveBar :dirty="composeDirty" hint="仅影响新 Compose 项目" :saving="composeSaving" :disabled="loading" label="保存策略" @save="saveCompose" />

        <div class="my-4 border-t border-slate-100"></div>
        <p class="mb-2 text-[11px] font-medium uppercase tracking-wider text-slate-400">限流 / 会话</p>
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <label :class="labelClass">全局限流</label>
            <input v-model="security.rateLimitPerMin" type="number" min="1" :disabled="securitySaving" :class="fieldClass" @input="markSecurityDirty" />
          </div>
          <div>
            <label :class="labelClass">认证失败限流</label>
            <input v-model="security.authFailureLimitPerMin" type="number" min="1" :disabled="securitySaving" :class="fieldClass" @input="markSecurityDirty" />
          </div>
          <div>
            <label :class="labelClass">会话 TTL（秒）</label>
            <input v-model="security.sessionTtlSec" type="number" min="60" :disabled="securitySaving" :class="fieldClass" @input="markSecurityDirty" />
          </div>
        </div>
        <SettingsSaveBar :dirty="securityDirty" hint="全局限流按基线 60 等比缩放" :saving="securitySaving" :disabled="loading" label="保存限流" @save="saveSecurity" />
      </SectionCard>

      <!-- 服务接入（摘要） -->
      <SectionCard class="mb-5 break-inside-avoid p-5 shadow-sm">
        <template #header>
          <div class="w-full border-b border-slate-100 pb-3">
            <h3 class="text-base font-semibold tracking-tight text-slate-900">服务接入</h3>
            <p class="mt-1 text-xs leading-5 text-slate-500">镜像源、地址池与告警白名单。</p>
          </div>
        </template>

        <div class="space-y-3">
          <div class="rounded-xl border border-slate-100 bg-slate-50/70 p-3.5">
            <div class="mb-2 flex items-center justify-between gap-2">
              <p class="text-xs font-semibold text-slate-900">镜像源</p>
              <button type="button" :class="ghostBtnClass" @click="openImageSource">管理</button>
            </div>
            <div class="space-y-1.5">
              <SettingsSummaryRow label="前缀" :value="imageSource || '未设置'" mono :muted="!imageSource" />
              <SettingsSummaryRow label="私有仓库" :value="`${registryCount} 个`" />
            </div>
          </div>

          <div class="rounded-xl border border-slate-100 bg-slate-50/70 p-3.5">
            <div class="mb-2 flex items-center justify-between gap-2">
              <p class="text-xs font-semibold text-slate-900">网络地址池</p>
              <button type="button" :class="ghostBtnClass" @click="openNetworking">编辑</button>
            </div>
            <div class="space-y-1.5">
              <SettingsSummaryRow label="地址池" :value="networking.composeManagedSubnetPool" mono />
              <SettingsSummaryRow label="前缀" :value="`/${networking.composeManagedSubnetPrefix}`" />
            </div>
          </div>

          <div class="rounded-xl border border-slate-100 bg-slate-50/70 p-3.5">
            <div class="mb-2 flex items-center justify-between gap-2">
              <p class="text-xs font-semibold text-slate-900">告警 / 白名单</p>
              <button type="button" :class="ghostBtnClass" @click="openAlerts">编辑</button>
            </div>
            <div class="space-y-1.5">
              <SettingsSummaryRow label="Webhook" :value="webhookSet ? (webhookMasked || '已配置') : '未配置'" mono :muted="!webhookSet" />
              <SettingsSummaryRow label="超时" :value="`${webhookTimeout} 秒`" />
              <SettingsSummaryRow label="IP 白名单" :value="allowedIpCount ? `${allowedIpCount} 条` : '不限制'" />
            </div>
          </div>
        </div>
      </SectionCard>

      <!-- 会话安全 -->
      <SectionCard class="mb-5 break-inside-avoid p-5 shadow-sm">
        <template #header>
          <div class="w-full border-b border-slate-100 pb-3">
            <h3 class="text-base font-semibold tracking-tight text-slate-900">会话安全</h3>
            <p class="mt-1 text-xs leading-5 text-slate-500">一次性登录链接，以及紧急吊销全部会话。</p>
          </div>
        </template>

        <div class="space-y-3">
          <div class="rounded-xl border border-slate-100 bg-slate-50/70 p-3.5">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p class="text-xs font-semibold text-slate-900">登录链接</p>
                <p class="mt-0.5 text-[12px] text-slate-600">短时有效，兑换一次即作废。</p>
              </div>
              <button type="button" :class="ghostBtnClass" :disabled="loginTicket.loading" @click="issueLoginTicket">
                {{ loginTicket.loading ? '签发中...' : '生成' }}
              </button>
            </div>
            <div v-if="loginTicket.url" class="mt-3 flex gap-2">
              <input
                :value="loginTicket.url"
                readonly
                class="min-w-0 flex-1 rounded-xl border border-slate-200 bg-white px-3 py-2 font-mono text-[11px] text-slate-700"
                @focus="$event.target.select()"
              />
              <button type="button" :class="ghostBtnClass" class="flex-shrink-0" @click="copyLoginTicket">复制</button>
            </div>
            <p v-if="loginTicket.url" class="mt-1.5 text-[11px] text-slate-500">{{ loginTicket.expiresIn }} 秒内有效</p>
          </div>

          <div class="rounded-xl border border-rose-200 bg-rose-50 p-3.5">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p class="text-xs font-semibold text-rose-900">吊销全部会话</p>
                <p class="mt-0.5 text-[12px] text-rose-800">当前页也会退出，需用 API Key 重新登录。</p>
              </div>
              <button
                type="button"
                class="inline-flex h-8 items-center justify-center rounded-[10px] border border-[#922f2f] bg-[#922f2f] px-3 text-xs font-medium text-white transition hover:border-[#7b2929] hover:bg-[#7b2929] active:translate-y-[0.5px]"
                @click="confirmSignOutAll"
              >吊销</button>
            </div>
          </div>
        </div>
      </SectionCard>
    </div>

    <ConfirmModal
      :visible="confirmModal.open"
      :title="confirmModal.title"
      :message="confirmModal.message"
      :danger="confirmModal.danger"
      :loading="confirmModal.loading"
      confirm-text="吊销会话"
      @confirm="onConfirm"
      @cancel="onCancelConfirm"
    />
  </section>
</template>
