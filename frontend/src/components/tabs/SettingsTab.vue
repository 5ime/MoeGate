<script setup>
import { ref } from 'vue';
import ConfirmModal from '../ConfirmModal.vue';
import SectionCard from '../ui/SectionCard.vue';
import SettingsSaveBar from '../ui/SettingsSaveBar.vue';
import SettingsSummaryRow from '../ui/SettingsSummaryRow.vue';
import InfoTooltip from '../ui/InfoTooltip.vue';
import ToggleOption from '../ui/ToggleOption.vue';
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
  webhookSet,
  webhookMasked,
  webhookTimeout,
  alertCategorySummary,
  allowedIpCount,
  registryCount,
  updatedAtText,
  imageSource,
  allowBuildImageReuse,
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
  ticketIssuing,
  ticketTtlSec,
  issuedTicket,
  issueLoginTicketLink,
  copyIssuedLoginUrl,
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
const labelClass = 'field-label';
const ghostBtnClass = 'inline-flex h-8 items-center justify-center rounded-[10px] border border-slate-200 bg-white px-3 text-xs font-medium text-slate-900 transition hover:border-[#d2d5dc] hover:bg-[#fbfbfc] active:translate-y-[0.5px] disabled:cursor-not-allowed disabled:opacity-55';
</script>

<template>
  <section class="space-y-5">
    <div class="panel-card">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p class="tab-eyebrow">配置中心</p>
          <h2 class="tab-title">运行配置与安全</h2>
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
            <label :class="labelClass" for="defaultsMaxTime">
              最大时长（秒）
              <InfoTooltip text="新建容器未填存活时间时，使用此默认值" />
            </label>
            <input id="defaultsMaxTime" v-model="defaults.maxTime" type="number" min="1" :disabled="defaultsSaving" :class="fieldClass" @input="markDefaultsDirty" />
          </div>
          <div>
            <label :class="labelClass" for="defaultsMemoryLimit">
              内存
              <InfoTooltip text="默认内存上限，如 512m、2g；留空不限制" />
            </label>
            <input id="defaultsMemoryLimit" v-model="defaults.memoryLimit" type="text" placeholder="512m / 2g" :disabled="defaultsSaving" :class="fieldClass" @input="markDefaultsDirty" />
          </div>
          <div>
            <label :class="labelClass" for="defaultsMinPort">
              起始端口
              <InfoTooltip text="随机端口分配的默认下界；创建表单可再收窄" />
            </label>
            <input id="defaultsMinPort" v-model="defaults.minPort" type="number" min="1024" :disabled="defaultsSaving" :class="fieldClass" @input="markDefaultsDirty" />
          </div>
          <div>
            <label :class="labelClass" for="defaultsMaxPort">
              结束端口
              <InfoTooltip text="随机端口分配的默认上界" />
            </label>
            <input id="defaultsMaxPort" v-model="defaults.maxPort" type="number" max="65535" :disabled="defaultsSaving" :class="fieldClass" @input="markDefaultsDirty" />
          </div>
          <div>
            <label :class="labelClass" for="defaultsCpuLimit">
              CPU（核）
              <InfoTooltip text="默认 CPU 核数上限，支持小数；留空不限制" />
            </label>
            <input id="defaultsCpuLimit" v-model="defaults.cpuLimit" type="text" placeholder="留空不限制" :disabled="defaultsSaving" :class="fieldClass" @input="markDefaultsDirty" />
          </div>
          <div>
            <label :class="labelClass" for="defaultsCpuShares">
              CPU Shares
              <InfoTooltip text="相对权重（默认 1024），仅在 CPU 争用时生效" />
            </label>
            <input id="defaultsCpuShares" v-model="defaults.cpuShares" type="number" min="0" :disabled="defaultsSaving" :class="fieldClass" @input="markDefaultsDirty" />
          </div>
        </div>
        <SettingsSaveBar :dirty="defaultsDirty" hint="已运行容器不受影响" :saving="defaultsSaving" :disabled="loading" label="保存默认值" @save="saveDefaults" />

        <div class="my-4 border-t border-slate-100"></div>
        <p class="mb-2 text-[11px] font-medium uppercase tracking-wider text-slate-400">配额</p>
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label :class="labelClass" for="settingsMaxContainers">
              最大容器数
              <InfoTooltip text="同时运行的容器上限；达到后创建会失败" />
            </label>
            <input id="settingsMaxContainers" v-model="quota.maxContainers" type="number" min="1" :disabled="quotaSaving" :class="fieldClass" @input="markQuotaDirty" />
          </div>
          <div>
            <label :class="labelClass" for="settingsMaxRenewTimes">
              最大续期次数
              <InfoTooltip text="单个容器允许续期的次数；0 表示禁止续期" />
            </label>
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
          <ToggleOption
            layout="card"
            label="启用能力"
            description="允许靶机挂载抓包"
            :model-value="traffic.enabled"
            :disabled="trafficSaving || !trafficStorageReady"
            @update:modelValue="traffic.enabled = $event; markTrafficDirty()"
          />
          <ToggleOption
            layout="card"
            label="新建默认抓包"
            description="新建靶机时自动开始"
            :model-value="traffic.defaultCapture"
            :disabled="trafficSaving"
            @update:modelValue="traffic.defaultCapture = $event; markTrafficDirty()"
          />
          <div>
            <label :class="labelClass">
              保留（小时）
              <InfoTooltip text="pcap 保留时长；超时文件会被清理。0 表示按其他配额规则处理" />
            </label>
            <input v-model="traffic.retentionHours" type="number" min="0" :disabled="trafficSaving" :class="fieldClass" @input="markTrafficDirty" />
          </div>
          <div>
            <label :class="labelClass">
              配额（MB）
              <InfoTooltip text="单靶机抓包总容量上限；超出后按轮转策略丢弃旧文件" />
            </label>
            <input v-model="traffic.quotaMb" type="number" min="0" :disabled="trafficSaving" :class="fieldClass" @input="markTrafficDirty" />
          </div>
          <div class="sm:col-span-2">
            <label :class="labelClass">
              BPF 过滤
              <InfoTooltip text="传给 tcpdump 的过滤表达式；留空抓取全部流量，例如 not port 22" />
            </label>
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
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <label :class="labelClass">
              策略
              <InfoTooltip text="ctf 允许特权/宿主机挂载等高危项；strict 直接拒绝" />
            </label>
            <select v-model="compose.policy" :disabled="composeSaving" :class="fieldClass" @change="markComposeDirty">
              <option value="ctf">ctf（允许高危）</option>
              <option value="strict">strict（拒绝高危）</option>
            </select>
          </div>
          <div>
            <label :class="labelClass">
              未知字段
              <InfoTooltip text="遇到永久不支持的 Compose 字段时：warn 仅提示，error 阻断创建" />
            </label>
            <select v-model="compose.unsupported" :disabled="composeSaving" :class="fieldClass" @change="markComposeDirty">
              <option value="warn">warn</option>
              <option value="error">error</option>
            </select>
          </div>
          <div>
            <label :class="labelClass">
              依赖就绪等待（秒）
              <InfoTooltip text="按 depends_on 启动后等待服务进入 running；0 关闭。不做 healthcheck，超时仅警告" />
            </label>
            <input
              v-model="compose.dependencyWaitSec"
              type="number"
              min="0"
              max="300"
              :disabled="composeSaving"
              :class="fieldClass"
              @input="markComposeDirty"
            />
          </div>
        </div>
        <SettingsSaveBar :dirty="composeDirty" hint="仅影响新 Compose 项目" :saving="composeSaving" :disabled="loading" label="保存策略" @save="saveCompose" />

        <div class="my-4 border-t border-slate-100"></div>
        <p class="mb-2 text-[11px] font-medium uppercase tracking-wider text-slate-400">限流 / 会话</p>
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <label :class="labelClass">
              全局限流
              <InfoTooltip text="每分钟允许的 API 请求数（按基线 60 等比缩放）" />
            </label>
            <input v-model="security.rateLimitPerMin" type="number" min="1" :disabled="securitySaving" :class="fieldClass" @input="markSecurityDirty" />
          </div>
          <div>
            <label :class="labelClass">
              认证失败限流
              <InfoTooltip text="每分钟允许的登录/鉴权失败次数，超出后暂时拒绝" />
            </label>
            <input v-model="security.authFailureLimitPerMin" type="number" min="1" :disabled="securitySaving" :class="fieldClass" @input="markSecurityDirty" />
          </div>
          <div>
            <label :class="labelClass">
              会话 TTL（秒）
              <InfoTooltip text="WebUI 登录会话的空闲/存活上限，到期需重新登录" />
            </label>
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
              <SettingsSummaryRow label="构建复用" :value="allowBuildImageReuse ? '允许' : '强制重建'" />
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
              <SettingsSummaryRow label="推送类别" :value="alertCategorySummary" :muted="alertCategorySummary === '未启用'" />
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
            <p class="mt-1 text-xs leading-5 text-slate-500">签发临时入口或紧急吊销全部会话。</p>
          </div>
        </template>

        <div class="mb-3 rounded-xl border border-slate-100 bg-slate-50/70 p-3.5">
          <div class="flex flex-wrap items-end justify-between gap-3">
            <div class="min-w-[12rem] flex-1">
              <p class="text-xs font-semibold text-slate-900">一键登录票</p>
              <p class="mt-0.5 text-[12px] text-slate-600">签发短时一次性链接，给值班临时管理入口；打开后自动兑换 Session。</p>
              <label :class="labelClass" class="mt-2 inline-flex items-center gap-1.5">
                有效期（秒）
                <InfoTooltip text="范围 5–300；默认 60。链接只能使用一次。" />
              </label>
              <input
                v-model="ticketTtlSec"
                type="number"
                min="5"
                max="300"
                :disabled="ticketIssuing || loading"
                :class="fieldClass"
              />
            </div>
            <button
              type="button"
              :class="ghostBtnClass"
              :disabled="ticketIssuing || loading"
              @click="issueLoginTicketLink"
            >{{ ticketIssuing ? '签发中...' : '签发链接' }}</button>
          </div>
          <div v-if="issuedTicket?.login_url" class="mt-3 space-y-2">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <SettingsSummaryRow
                label="有效"
                :value="`${issuedTicket.expires_in} 秒`"
              />
              <button type="button" :class="ghostBtnClass" @click="copyIssuedLoginUrl">复制链接</button>
            </div>
            <p class="break-all rounded-lg border border-slate-200 bg-white px-3 py-2 font-mono text-[11px] text-slate-800">
              {{ issuedTicket.login_url }}
            </p>
          </div>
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
