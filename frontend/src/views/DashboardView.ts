import { CameraPreset, GreenhouseScene } from "../scene/GreenhouseScene";
import { greenhouseClient } from "../services/greenhouseClient";
import {
  CONTRACT,
  DeviceId,
  GreenhouseSnapshot,
  GrowthStage,
  PresetId,
  RealRegionKey,
  SensorKey,
  STAGE_OPTIMAL_RANGES,
  WeatherMode,
} from "../types";

type UiTheme = "spacex" | "dji";
const THEME_KEY = "berrytwin_ui_theme";

function loadSavedTheme(): UiTheme {
  try {
    return localStorage.getItem(THEME_KEY) === "dji" ? "dji" : "spacex";
  } catch {
    return "spacex";
  }
}

function buildSparklineSvg(
  values: number[],
  min: number,
  max: number,
  ok: boolean,
  theme: UiTheme
): string {
  const w = 268;
  const h = 22;
  const pts = values.length > 1 ? values : [min, max];
  const lo = Math.min(...pts, min);
  const hi = Math.max(...pts, max);
  const span = Math.max(1e-3, hi - lo);
  const coords = pts.map((v, idx) => {
    const x = (idx / Math.max(1, pts.length - 1)) * w;
    const y = h - 2 - ((v - lo) / span) * (h - 4);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const stroke = ok
    ? theme === "dji"
      ? "#0070d5"
      : "#f0f0fa"
    : theme === "dji"
    ? "#be4e04"
    : "#fa8c16";
  return `
    <svg class="sparkline-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
      <polyline points="${coords.join(" ")}" fill="none" stroke="${stroke}" stroke-width="1.35" stroke-linecap="square" stroke-linejoin="miter" />
    </svg>
  `;
}

export class DashboardView {
  private root: HTMLElement;
  private sceneEngine: GreenhouseScene | null = null;
  private unsub: (() => void) | null = null;
  private presentationMode = false;
  private labelsVisible = true;
  private popoverOpen = false;
  private uiTheme: UiTheme = loadSavedTheme();

  constructor(root: HTMLElement) {
    this.root = root;
    this.renderShell();
    this.bindEvents();

    const canvasHost = this.root.querySelector<HTMLElement>("#three-host");
    if (canvasHost) {
      this.sceneEngine = new GreenhouseScene(canvasHost, (status, msg) => {
        const badge = this.root.querySelector<HTMLElement>("#model-status");
        if (!badge) return;
        if (status === "loading") {
          badge.textContent = "MODEL LOADING · BERRYTWIN 2.38 MB";
          badge.className = "model-pill loading";
        } else if (status === "ready") {
          badge.textContent = "TWIN ACTIVE";
          badge.className = "model-pill ready";
          window.setTimeout(() => badge.classList.add("fade"), 2000);
        } else {
          badge.textContent = msg || "MODEL LOAD FAILED";
          badge.className = "model-pill error";
        }
      });
    }

    this.unsub = greenhouseClient.subscribe((snap) => this.updateUI(snap));
  }

  private renderShell(): void {
    const sensorEntries = Object.entries(CONTRACT.sensors) as [
      SensorKey,
      (typeof CONTRACT.sensors)[SensorKey]
    ][];

    const stageOptions = CONTRACT.growth_stages
      .map((st) => `<option value="${st}">${st}</option>`)
      .join("");

    this.root.innerHTML = `
      <div class="dashboard-layout" id="dash-root" data-theme="${this.uiTheme}">
        <div id="three-host" class="three-canvas-host"></div>

        <!-- Top Mission Control Bar (SpaceX Overlay / DJI Header) -->
        <header class="hud-topbar">
          <div class="brand-group">
            <div class="brand-title-row">
              <span class="brand-en">BERRYTWIN</span>
              <span class="brand-sep">/</span>
              <span class="brand-title">莓智控 01号温室</span>
            </div>
            <div class="brand-sub-row">
              <span id="conn-badge" class="status-pill mock">LOCAL</span>
              <span class="stage-pill" id="stage-pill">现蕾开花期</span>
            </div>
          </div>

          <div class="topbar-center">
            <div class="weather-group" title="外部气象环境切换">
              <button class="w-btn active" data-weather="sunny">晴朗</button>
              <button class="w-btn" data-weather="rainy">阴雨</button>
              <button class="w-btn" data-weather="snow">寒潮</button>
              <button class="w-btn" data-weather="heatwave">高温</button>
              <button class="w-btn" data-weather="night">夜间</button>
            </div>

            <div class="popover-anchor">
              <button class="ui-pill-btn" id="btn-scene-drawer" aria-expanded="false">
                <span>场景与气象</span>
                <span class="chevron">▾</span>
              </button>
              <div class="scene-popover hidden" id="scene-popover">
                <div class="pop-section">
                  <div class="pop-label">GROWTH STAGE / 草莓生育期</div>
                  <select id="stage-select" class="ui-select">${stageOptions}</select>
                </div>
                <div class="pop-section">
                  <div class="pop-label">SCENARIO PRESETS / 演示剧本与冲突考题</div>
                  <div class="pop-grid">
                    <button class="ui-chip" data-preset="act1_cold_wave">Act 1 寒潮</button>
                    <button class="ui-chip" data-preset="act2_low_light_and_freeze_guardrail">Act 2 补光与护栏</button>
                    <button class="ui-chip" data-preset="act3_powdery_mildew">Act 3 白粉病</button>
                    <button class="ui-chip warn" data-preset="conflict_humid_cold">高湿寒潮冲突</button>
                  </div>
                </div>
                <div class="pop-section">
                  <div class="pop-label">METEOROLOGY / Open-Meteo 真实产区</div>
                  <div class="pop-row">
                    <select id="region-select" class="ui-select">
                      <option value="dandong">辽宁丹东</option>
                      <option value="changfeng">安徽长丰</option>
                      <option value="wuhan">湖北武汉</option>
                      <option value="yantai">山东烟台</option>
                    </select>
                    <button class="ui-chip primary" id="btn-sync-real">同步实况</button>
                  </div>
                </div>
                <div class="pop-footer">
                  <div class="pop-row">
                    <a class="ui-chip primary" href="/trace" target="_blank" rel="noopener">消费者溯源页</a>
                    <button class="ui-chip ghost" id="btn-reset" style="flex:1">复位稳态</button>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div class="topbar-right">
            <button class="autopilot-switch on" id="btn-autopilot" title="AI 自动托管开关">
              <span class="sw-track"><span class="sw-thumb"></span></span>
              <span class="sw-text" id="autopilot-text">AI 托管</span>
            </button>
            <button class="ui-pill-btn accent" id="btn-ai-inspect">巡检</button>
            <button class="ui-pill-btn active" id="btn-labels-toggle" title="切换 3D 浮标">浮标</button>
            <button class="ui-pill-btn" id="btn-present" title="纯净演示模式">纯净</button>
            <button class="ui-pill-btn" id="btn-theme-toggle" title="切换 SpaceX 暗色 / DJI 浅色系统">${this.uiTheme.toUpperCase()}</button>
            <button class="ui-pill-btn" id="btn-conn-modal" title="后端与 AgentArts 配置">配置</button>
            <a class="ui-pill-btn link" href="/mobile" target="_blank" rel="noopener">手机端</a>
          </div>
        </header>

        <!-- Compact strip shown only during Presentation Mode -->
        <div class="present-strip" id="present-strip">
          <span id="present-summary">现蕾开花期 · 21.5°C · 62%RH</span>
          <button class="ui-chip" id="btn-exit-present">退出纯净 (ESC)</button>
        </div>

        <!-- Pending Approval Alert Banner -->
        <div id="approval-banner" class="approval-banner hidden">
          <div class="banner-text" id="approval-banner-text"></div>
          <a class="banner-action" href="/mobile" target="_blank" rel="noopener">前往手机端审批 ›</a>
        </div>

        <div id="model-status" class="model-pill loading">INITIALIZING 3D...</div>

        <!-- Left HUD: Telemetry & Thermodynamics -->
        <aside class="hud-panel left-panel">
          <div class="panel-header">
            <span>TELEMETRY / 棚内遥测</span>
            <span class="panel-tag" id="source-tag">仿真引擎</span>
          </div>
          <div class="agronomy-grid" id="agronomy-grid">
            <div class="agro-card">
              <span class="agro-k">VPD 蒸腾压差</span>
              <strong class="agro-v" id="agro-vpd">--</strong>
              <small class="agro-s" id="agro-vpd-s">--</small>
            </div>
            <div class="agro-card">
              <span class="agro-k">露点 / 结露余量</span>
              <strong class="agro-v" id="agro-dew">--</strong>
              <small class="agro-s" id="agro-dew-s">--</small>
            </div>
            <div class="agro-card">
              <span class="agro-k">DLI 日累积光量子</span>
              <strong class="agro-v" id="agro-dli">--</strong>
              <small class="agro-s" id="agro-dli-s">目标 14.0</small>
            </div>
            <div class="agro-card">
              <span class="agro-k">椰糠 EC / pH</span>
              <strong class="agro-v" id="agro-ecph">--</strong>
              <small class="agro-s" id="agro-power">功耗 -- kW</small>
            </div>
          </div>
          <div class="real-weather-banner hidden" id="real-weather-banner"></div>
          <div class="sensor-list" id="sensor-list">
            ${sensorEntries
              .map(
                ([key, meta]) => `
              <div class="sensor-card" data-sensor="${key}">
                <div class="sensor-row">
                  <span class="sensor-label">${meta.label}</span>
                  <span class="sensor-value"><strong id="val-${key}">--</strong> <small>${meta.unit}</small></span>
                </div>
                <div class="sensor-range-row">
                  <span class="range-hint" id="range-${key}">适宜 --</span>
                  <span class="state-dot" id="dot-${key}"></span>
                </div>
                <div class="sparkline-box" id="spark-${key}"></div>
                <input
                  type="range"
                  class="fault-slider"
                  data-slider="${key}"
                  min="${meta.min}"
                  max="${meta.max}"
                  step="${key === "light_intensity" || key === "co2" ? 100 : 0.5}"
                  value="${meta.default}"
                />
              </div>
            `
              )
              .join("")}
          </div>
        </aside>

        <!-- Right HUD: Actuators & Decision Logs -->
        <aside class="hud-panel right-panel">
          <div class="panel-header">
            <span>ACTUATORS / 硬件闭环</span>
            <span class="panel-tag">MCP 5 设备</span>
          </div>

          <div class="device-section">
            <div class="section-caption low">AUTO · 低风险设备（AI 自动执行）</div>
            <div class="device-grid">
              ${this.renderDeviceCard("grow_light")}
              ${this.renderDeviceCard("exhaust_fan")}
            </div>
          </div>

          <div class="device-section">
            <div class="section-caption high">GUARDRAIL · 高风险设备（须手机审批）</div>
            <div class="device-grid">
              ${this.renderDeviceCard("roof_vent")}
              ${this.renderDeviceCard("drip_pump")}
              ${this.renderDeviceCard("heater")}
            </div>
          </div>

          <div class="panel-header log-header">
            <span>DECISION LOG / 决策记录</span>
            <span class="panel-tag" id="pending-count-tag">0 待审批</span>
          </div>
          <div class="log-feed" id="log-feed"></div>
        </aside>

        <!-- Bottom Camera Preset Pill Bar -->
        <div class="camera-bar">
          <button class="cam-btn active" data-cam="overview">山水全景</button>
          <button class="cam-btn" data-cam="iso">温室近景</button>
          <button class="cam-btn" data-cam="interior">室内草莓</button>
          <button class="cam-btn" data-cam="roof">屋脊天窗</button>
          <button class="cam-btn" data-cam="utility">风机水泵</button>
        </div>

        <!-- Backend + Huawei Cloud AgentArts Config Modal -->
        <div id="conn-modal" class="modal-backdrop hidden">
          <div class="modal-card">
            <div class="modal-head">
              <h3>系统联调与华为云 AgentArts 配置</h3>
              <button class="modal-close" id="btn-close-modal">✕</button>
            </div>

            <div class="modal-section">
              <div class="modal-sec-title">1. FastAPI 实时后端地址</div>
              <p class="modal-desc">
                默认同源代理 <code>/api</code>。若需指向自定义后端，可填 <code>http://IP:8000</code>。
              </p>
              <label class="modal-field">
                <input id="input-backend-url" type="text" placeholder="留空则使用同源代理 (/api)" />
              </label>
              <div id="modal-msg" class="modal-msg"></div>
              <div class="modal-actions">
                <button class="ui-chip" id="btn-to-mock">切回本地仿真</button>
                <button class="ui-chip primary" id="btn-connect-live">测试并连接后端</button>
              </div>
            </div>

            <div class="modal-divider"></div>

            <div class="modal-section">
              <div class="modal-sec-title">2. 华为云 AgentArts 对话 / Webhook 接入</div>
              <p class="modal-desc">
                绑定后，手机端问答、看图诊病与产销文案将直连华为云 AgentArts 工作流（留空则使用本地引擎）。
              </p>
              <label class="modal-field">
                <span>AgentArts API / Webhook URL</span>
                <input id="input-agentarts-url" type="text" placeholder="https://agentarts.../invocations" />
              </label>
              <label class="modal-field">
                <span>Bearer Token（可选）</span>
                <input id="input-agentarts-token" type="password" placeholder="留空保持当前服务端配置" />
              </label>
              <label class="modal-field">
                <span>3. 社媒 / 社群发布 Webhook（可选）</span>
                <input id="input-publish-webhook" type="text" placeholder="https://open.feishu.cn/open-apis/bot/v2/hook/..." />
              </label>
              <div id="agentarts-msg" class="modal-msg"></div>
              <div class="modal-actions">
                <button class="ui-chip primary" id="btn-save-agentarts">保存配置</button>
              </div>
            </div>
          </div>
        </div>
      </div>
    `;
  }

  private renderDeviceCard(id: DeviceId): string {
    const spec = CONTRACT.devices[id];
    const [onState, offState] = spec.allowed_states;
    const isHigh = spec.requires_human_approval;
    return `
      <div class="device-card ${isHigh ? "high-risk" : "low-risk"}" data-device="${id}">
        <div class="device-head">
          <span class="device-name">${spec.label}</span>
          <span class="device-state-badge" id="dev-badge-${id}">${spec.default_state}</span>
        </div>
        <div class="device-actions">
          <button class="dev-btn" data-dev="${id}" data-act="${onState}">
            ${isHigh ? "申请 " : ""}${onState}
          </button>
          <button class="dev-btn secondary" data-dev="${id}" data-act="${offState}">
            ${isHigh ? "申请 " : ""}${offState}
          </button>
        </div>
      </div>
    `;
  }

  private togglePopover(force?: boolean): void {
    this.popoverOpen = force !== undefined ? force : !this.popoverOpen;
    const pop = this.root.querySelector<HTMLElement>("#scene-popover");
    const btn = this.root.querySelector<HTMLButtonElement>("#btn-scene-drawer");
    pop?.classList.toggle("hidden", !this.popoverOpen);
    btn?.classList.toggle("active", this.popoverOpen);
    btn?.setAttribute("aria-expanded", String(this.popoverOpen));
  }

  private togglePresentation(force?: boolean): void {
    this.presentationMode = force !== undefined ? force : !this.presentationMode;
    this.root
      .querySelector("#dash-root")
      ?.classList.toggle("is-presenting", this.presentationMode);
    if (this.presentationMode) {
      this.togglePopover(false);
    }
  }

  private onKeyDown = (ev: KeyboardEvent): void => {
    if (ev.key === "Escape") {
      if (this.popoverOpen) this.togglePopover(false);
      if (this.presentationMode) this.togglePresentation(false);
    }
  };

  private onDocClick = (ev: MouseEvent): void => {
    if (!this.popoverOpen) return;
    const anchor = this.root.querySelector(".popover-anchor");
    if (anchor && !anchor.contains(ev.target as Node)) {
      this.togglePopover(false);
    }
  };

  private bindEvents(): void {
    window.addEventListener("keydown", this.onKeyDown);
    document.addEventListener("click", this.onDocClick);

    this.root.querySelector("#btn-theme-toggle")?.addEventListener("click", (ev) => {
      this.uiTheme = this.uiTheme === "spacex" ? "dji" : "spacex";
      try {
        localStorage.setItem(THEME_KEY, this.uiTheme);
      } catch {
        // ignore
      }
      this.root.querySelector("#dash-root")?.setAttribute("data-theme", this.uiTheme);
      (ev.currentTarget as HTMLButtonElement).textContent = this.uiTheme.toUpperCase();
      this.updateUI(greenhouseClient.getSnapshot());
    });

    this.root.querySelector("#btn-scene-drawer")?.addEventListener("click", (ev) => {
      ev.stopPropagation();
      this.togglePopover();
    });

    const stageSel = this.root.querySelector<HTMLSelectElement>("#stage-select");
    stageSel?.addEventListener("change", () => {
      void greenhouseClient.setGrowthStage(stageSel.value as GrowthStage);
    });

    this.root.querySelectorAll<HTMLButtonElement>("[data-preset]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const pid = btn.dataset.preset as PresetId;
        void greenhouseClient.applyPreset(pid);
        this.togglePopover(false);
      });
    });

    this.root.querySelectorAll<HTMLButtonElement>("[data-weather]").forEach((btn) => {
      btn.addEventListener("click", () => {
        void greenhouseClient.setWeatherMode(btn.dataset.weather as WeatherMode);
      });
    });

    this.root.querySelector("#btn-autopilot")?.addEventListener("click", () => {
      const next = !greenhouseClient.getSnapshot().ai_autopilot;
      void greenhouseClient.setAutopilot(next);
    });

    this.root.querySelector("#btn-sync-real")?.addEventListener("click", async (ev) => {
      const btn = ev.currentTarget as HTMLButtonElement;
      const sel = this.root.querySelector<HTMLSelectElement>("#region-select");
      const region = (sel?.value || "dandong") as RealRegionKey;
      btn.textContent = "同步中...";
      await greenhouseClient.syncRealWeather(region);
      btn.textContent = "同步实况";
      this.togglePopover(false);
    });

    this.root.querySelector("#btn-labels-toggle")?.addEventListener("click", (ev) => {
      this.labelsVisible = !this.labelsVisible;
      (ev.currentTarget as HTMLButtonElement).classList.toggle("active", this.labelsVisible);
      this.sceneEngine?.setLabelsVisible(this.labelsVisible);
      this.sceneEngine?.updateTelemetryOverlay(greenhouseClient.getSnapshot());
    });

    this.root.querySelector("#btn-present")?.addEventListener("click", () => {
      this.togglePresentation(true);
    });
    this.root.querySelector("#btn-exit-present")?.addEventListener("click", () => {
      this.togglePresentation(false);
    });

    this.root.querySelector("#btn-reset")?.addEventListener("click", () => {
      void greenhouseClient.resetState();
      this.togglePopover(false);
    });

    this.root.querySelector("#btn-ai-inspect")?.addEventListener("click", () => {
      void greenhouseClient.runAiInspection();
    });

    const modal = this.root.querySelector<HTMLElement>("#conn-modal");
    const urlInput = this.root.querySelector<HTMLInputElement>("#input-backend-url");
    const aaUrlInput = this.root.querySelector<HTMLInputElement>("#input-agentarts-url");
    const aaTokenInput = this.root.querySelector<HTMLInputElement>("#input-agentarts-token");
    const pubHookInput = this.root.querySelector<HTMLInputElement>("#input-publish-webhook");
    const modalMsg = this.root.querySelector<HTMLElement>("#modal-msg");
    const aaMsg = this.root.querySelector<HTMLElement>("#agentarts-msg");

    this.root.querySelector("#btn-conn-modal")?.addEventListener("click", async () => {
      if (urlInput) urlInput.value = greenhouseClient.getSnapshot().backend_url;
      if (modalMsg) modalMsg.textContent = "";
      if (aaMsg) aaMsg.textContent = "";
      modal?.classList.remove("hidden");
      const cfg = await greenhouseClient.getAgentArtsConfig();
      if (cfg && aaUrlInput) {
        aaUrlInput.value = cfg.webhook_url || "";
        if (aaTokenInput) aaTokenInput.value = "";
        if (pubHookInput) pubHookInput.value = cfg.publish_webhook_url || "";
        if (aaMsg && cfg.connected) {
          aaMsg.textContent = "当前状态：已绑定华为云 AgentArts。";
          aaMsg.className = "modal-msg ok";
        }
      }
    });
    this.root.querySelector("#btn-close-modal")?.addEventListener("click", () => {
      modal?.classList.add("hidden");
    });
    this.root.querySelector("#btn-to-mock")?.addEventListener("click", () => {
      greenhouseClient.disconnectToMock();
      if (modalMsg) {
        modalMsg.textContent = "已切换为本地 1Hz 独立仿真模式。";
        modalMsg.className = "modal-msg";
      }
    });
    this.root.querySelector("#btn-connect-live")?.addEventListener("click", async () => {
      if (modalMsg) modalMsg.textContent = "正在探测 /api/health ...";
      const res = await greenhouseClient.connectLiveBackend(urlInput?.value || "");
      if (modalMsg) {
        modalMsg.textContent = res.message;
        modalMsg.className = `modal-msg ${res.ok ? "ok" : "err"}`;
      }
    });
    this.root.querySelector("#btn-save-agentarts")?.addEventListener("click", async () => {
      if (aaMsg) aaMsg.textContent = "正在保存配置...";
      const res = await greenhouseClient.saveAgentArtsConfig(
        aaUrlInput?.value || "",
        aaTokenInput?.value || "",
        pubHookInput?.value || ""
      );
      if (aaMsg) {
        aaMsg.textContent = res.message;
        aaMsg.className = `modal-msg ${res.ok ? "ok" : "err"}`;
      }
    });

    this.root.querySelectorAll<HTMLInputElement>("[data-slider]").forEach((input) => {
      input.addEventListener("input", () => {
        const key = input.dataset.slider as SensorKey;
        const val = Number(input.value);
        void greenhouseClient.overrideSensors({ [key]: val });
      });
    });

    this.root.querySelectorAll<HTMLButtonElement>("[data-dev]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const devId = btn.dataset.dev as DeviceId;
        const act = btn.dataset.act || "ON";
        const spec = CONTRACT.devices[devId];
        const reason = `监控大屏发起【${spec.label} → ${act}】控制请求`;
        void greenhouseClient.requestDeviceControl(devId, act, reason, "manual");
      });
    });

    this.root.querySelectorAll<HTMLButtonElement>("[data-cam]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.root.querySelectorAll(".cam-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        const cam = btn.dataset.cam as CameraPreset;
        this.sceneEngine?.setCameraPreset(cam);
      });
    });
  }

  private updateUI(snap: GreenhouseSnapshot): void {
    this.sceneEngine?.updateTelemetryOverlay(snap);

    const stageSel = this.root.querySelector<HTMLSelectElement>("#stage-select");
    if (stageSel && stageSel.value !== snap.growth_stage) {
      stageSel.value = snap.growth_stage;
    }
    const stagePill = this.root.querySelector<HTMLElement>("#stage-pill");
    if (stagePill) {
      stagePill.textContent = snap.growth_stage;
    }

    const presentSummary = this.root.querySelector<HTMLElement>("#present-summary");
    if (presentSummary) {
      presentSummary.textContent = `${snap.growth_stage} · ${snap.sensors.temperature.toFixed(1)}°C · ${snap.sensors.humidity.toFixed(0)}%RH · ${Math.round(snap.sensors.light_intensity)} Lux`;
    }

    this.root.querySelectorAll<HTMLButtonElement>("[data-weather]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.weather === snap.weather_mode);
    });

    const autoBtn = this.root.querySelector<HTMLButtonElement>("#btn-autopilot");
    if (autoBtn) {
      autoBtn.classList.toggle("on", snap.ai_autopilot);
    }

    const srcTag = this.root.querySelector<HTMLElement>("#source-tag");
    if (srcTag) {
      srcTag.textContent =
        snap.telemetry_source === "hardware"
          ? `LIVE:${snap.hardware_source_id || "ESP32"}`
          : "热力学引擎";
      srcTag.className = snap.telemetry_source === "hardware" ? "panel-tag ok" : "panel-tag";
    }

    const ag = snap.agronomy;
    if (ag) {
      const vpdEl = this.root.querySelector<HTMLElement>("#agro-vpd");
      const vpdSEl = this.root.querySelector<HTMLElement>("#agro-vpd-s");
      const dewEl = this.root.querySelector<HTMLElement>("#agro-dew");
      const dewSEl = this.root.querySelector<HTMLElement>("#agro-dew-s");
      const dliEl = this.root.querySelector<HTMLElement>("#agro-dli");
      const dliSEl = this.root.querySelector<HTMLElement>("#agro-dli-s");
      const ecphEl = this.root.querySelector<HTMLElement>("#agro-ecph");
      const pwrEl = this.root.querySelector<HTMLElement>("#agro-power");

      if (vpdEl) vpdEl.textContent = `${ag.vpd_kpa.toFixed(2)} kPa`;
      if (vpdSEl) {
        vpdSEl.textContent = ag.vpd_status;
        vpdSEl.className = `agro-s ${ag.vpd_status === "理想区间" ? "ok" : "warn"}`;
      }
      if (dewEl) dewEl.textContent = `${ag.dew_point_c.toFixed(1)}°C / +${ag.dew_margin_c.toFixed(1)}°C`;
      if (dewSEl) {
        dewSEl.textContent = `结露 · ${ag.condensation_risk}`;
        dewSEl.className = `agro-s ${ag.condensation_risk === "安全" ? "ok" : "warn"}`;
      }
      if (dliEl) dliEl.textContent = `${ag.dli_mol.toFixed(1)} mol`;
      if (dliSEl) dliSEl.textContent = `达标 ${ag.dli_progress_pct.toFixed(0)}%`;
      if (ecphEl) ecphEl.textContent = `${ag.ec_ms.toFixed(2)} / ${ag.ph.toFixed(1)}`;
      if (pwrEl) pwrEl.textContent = `${ag.power_kw.toFixed(2)} kW · ¥${ag.daily_cost_cny.toFixed(2)}`;
    }

    const rwEl = this.root.querySelector<HTMLElement>("#real-weather-banner");
    if (rwEl) {
      if (snap.real_weather) {
        rwEl.classList.remove("hidden");
        rwEl.textContent = snap.real_weather.summary;
      } else {
        rwEl.classList.add("hidden");
      }
    }

    const conn = this.root.querySelector<HTMLElement>("#conn-badge");
    if (conn) {
      conn.textContent = snap.mode === "live" ? "LIVE SYNC" : "LOCAL SIM";
      conn.className = `status-pill ${snap.mode}`;
    }

    const pending = snap.approvals.filter((a) => a.status === "PENDING");
    const banner = this.root.querySelector<HTMLElement>("#approval-banner");
    const bannerText = this.root.querySelector<HTMLElement>("#approval-banner-text");
    const pendingTag = this.root.querySelector<HTMLElement>("#pending-count-tag");
    if (pendingTag) {
      pendingTag.textContent = `${pending.length} 待审批`;
      pendingTag.className = pending.length > 0 ? "panel-tag danger" : "panel-tag";
    }
    if (banner && bannerText) {
      if (pending.length > 0) {
        const top = pending[0];
        banner.classList.remove("hidden");
        bannerText.textContent = `GUARDRAIL [${top.approval_id}] · ${top.risk_warning}`;
      } else {
        banner.classList.add("hidden");
      }
    }

    const ranges = STAGE_OPTIMAL_RANGES[snap.growth_stage] ?? STAGE_OPTIMAL_RANGES["现蕾开花期"];
    (Object.keys(CONTRACT.sensors) as SensorKey[]).forEach((key) => {
      const val = snap.sensors[key];
      const valEl = this.root.querySelector<HTMLElement>(`#val-${key}`);
      const rangeEl = this.root.querySelector<HTMLElement>(`#range-${key}`);
      const dotEl = this.root.querySelector<HTMLElement>(`#dot-${key}`);
      const sparkEl = this.root.querySelector<HTMLElement>(`#spark-${key}`);
      const sliderEl = this.root.querySelector<HTMLInputElement>(`[data-slider="${key}"]`);
      const [lo, hi] = ranges[key];
      const ok = val >= lo && val <= hi;

      if (valEl) {
        valEl.textContent =
          key === "light_intensity" || key === "co2" ? String(Math.round(val)) : val.toFixed(1);
      }
      if (rangeEl) rangeEl.textContent = `适宜 ${lo}~${hi}`;
      if (dotEl) dotEl.className = `state-dot ${ok ? "ok" : "warn"}`;
      if (sparkEl) {
        sparkEl.innerHTML = buildSparklineSvg(snap.history[key], lo, hi, ok, this.uiTheme);
      }
      if (sliderEl && document.activeElement !== sliderEl) {
        sliderEl.value = String(val);
      }
    });

    (Object.keys(CONTRACT.devices) as DeviceId[]).forEach((devId) => {
      const st = snap.devices[devId];
      const badge = this.root.querySelector<HTMLElement>(`#dev-badge-${devId}`);
      const card = this.root.querySelector<HTMLElement>(`[data-device="${devId}"]`);
      const active = st === "ON" || st === "OPEN";
      if (badge) {
        badge.textContent = st;
        badge.className = `device-state-badge ${active ? "active" : ""}`;
      }
      if (card) {
        card.classList.toggle("is-active", active);
      }
    });

    const logFeed = this.root.querySelector<HTMLElement>("#log-feed");
    if (logFeed) {
      logFeed.innerHTML = snap.logs
        .slice(0, 18)
        .map(
          (l) => `
          <div class="log-item ${l.level}">
            <div class="log-meta"><span class="log-tag">${l.tag}</span><span>${l.time}</span></div>
            <div class="log-msg">${l.message}</div>
          </div>
        `
        )
        .join("");
    }
  }

  public destroy(): void {
    window.removeEventListener("keydown", this.onKeyDown);
    document.removeEventListener("click", this.onDocClick);
    this.unsub?.();
    this.sceneEngine?.dispose();
  }
}
