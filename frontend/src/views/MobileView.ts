import { greenhouseClient } from "../services/greenhouseClient";
import { CONTRACT, DeviceId, GreenhouseSnapshot, SensorKey } from "../types";

type MobileTab = "approvals" | "diagnosis" | "status";

export class MobileView {
  private root: HTMLElement;
  private unsub: (() => void) | null = null;
  private activeTab: MobileTab = "approvals";

  // Interactive Act 3 diagnosis state (enforces 2 mandatory verification questions!)
  private previewImgUrl: string | null = null;
  private previewLabel: string | null = null;
  private q1Answer: "yes" | "no" | null = null;
  private q2Answer: "yes" | "no" | null = null;
  private diagnosisFeedback: string | null = null;
  private approvalError: string | null = null;
  private pinValue = "1234";

  constructor(root: HTMLElement) {
    this.root = root;
    this.unsub = greenhouseClient.subscribe((snap) => this.render(snap));
  }

  private render(snap: GreenhouseSnapshot): void {
    const pendingCount = snap.approvals.filter((a) => a.status === "PENDING").length;

    this.root.innerHTML = `
      <div class="mobile-shell">
        <header class="mobile-header">
          <div class="m-brand">
            <span>🍓 莓智控 · 农技移动终端</span>
            <small>${snap.growth_stage} · ${snap.mode === "live" ? "云端联机" : "跨端实时同步"}</small>
          </div>
          <a class="m-pc-btn" href="/">3D 大屏</a>
        </header>

        <main class="mobile-body">
          ${
            this.activeTab === "approvals"
              ? this.renderApprovalsTab(snap)
              : this.activeTab === "diagnosis"
              ? this.renderDiagnosisTab(snap)
              : this.renderStatusTab(snap)
          }
        </main>

        <nav class="mobile-tabbar">
          <button class="m-tab ${this.activeTab === "approvals" ? "active" : ""}" data-tab="approvals">
            🛡️ 安全审批 ${pendingCount > 0 ? `<em class="m-badge">${pendingCount}</em>` : ""}
          </button>
          <button class="m-tab ${this.activeTab === "diagnosis" ? "active" : ""}" data-tab="diagnosis">
            📷 看图诊病
          </button>
          <button class="m-tab ${this.activeTab === "status" ? "active" : ""}" data-tab="status">
            📊 棚况速览
          </button>
        </nav>
      </div>
    `;

    this.bindEvents();
  }

  private renderApprovalsTab(snap: GreenhouseSnapshot): string {
    const pending = snap.approvals.filter((a) => a.status === "PENDING");
    const history = snap.approvals.filter((a) => a.status !== "PENDING");

    return `
      <section class="m-section">
        <div class="m-pin-bar">
          <label>管理员操作 PIN</label>
          <input id="m-pin-input" type="password" value="${this.pinValue}" placeholder="默认 1234" />
        </div>
        ${this.approvalError ? `<div class="m-err">${this.approvalError}</div>` : ""}

        <h3 class="m-title">待人工二次确认（${pending.length}）</h3>
        ${
          pending.length === 0
            ? `<div class="m-empty">
                <p>当前暂无被物理护栏拦截的高风险指令。</p>
                <small>可在 PC 3D 大屏点击「顶窗 / 滴灌 / 暖风机」申请，或触发 Act 2 场景后在此实时接收审批卡片。</small>
               </div>`
            : pending
                .map(
                  (t) => `
              <div class="m-ticket pending">
                <div class="t-head">
                  <span class="t-id">${t.approval_id}</span>
                  <span class="t-time">${t.created_at}</span>
                </div>
                <div class="t-action">请求操作：<strong>${t.device_label} → ${t.action}</strong></div>
                <div class="t-warn">⚠️ ${t.risk_warning}</div>
                <div class="t-meta">
                  棚温 ${t.sensors_snapshot.temperature}°C · 湿度 ${t.sensors_snapshot.humidity}%RH · 土壤 ${t.sensors_snapshot.soil_moisture}%
                </div>
                <div class="t-reason">依据：${t.reason}</div>
                <div class="t-btns">
                  <button class="m-btn reject" data-decide="reject" data-id="${t.approval_id}">✕ 拒绝驳回</button>
                  <button class="m-btn approve" data-decide="approve" data-id="${t.approval_id}">✓ 批准执行</button>
                </div>
              </div>
            `
                )
                .join("")
        }

        ${
          history.length > 0
            ? `<h3 class="m-title">近期审批记录</h3>` +
              history
                .slice(0, 6)
                .map(
                  (t) => `
                <div class="m-ticket resolved ${t.status.toLowerCase()}">
                  <div class="t-head">
                    <span>${t.approval_id} · ${t.device_label} → ${t.action}</span>
                    <span class="t-status">${t.status === "APPROVED" ? "已放行" : "已驳回"}</span>
                  </div>
                  <small>${t.resolved_at || t.created_at} · ${t.resolved_by || "管理员"}</small>
                </div>
              `
                )
                .join("")
            : ""
        }
      </section>
    `;
  }

  private renderDiagnosisTab(snap: GreenhouseSnapshot): string {
    const bothAnswered = this.q1Answer !== null && this.q2Answer !== null;
    const confirmedPowdery = this.q1Answer === "yes" && this.q2Answer === "yes";

    return `
      <section class="m-section">
        <div class="m-card">
          <h3 class="m-title">多模态看图 + 反问核实诊病（工作流 C）</h3>
          <p class="m-desc">遵循农艺防误诊规范：识别疑似病害后，AI 必须先反问 2 个核实问题，确认后才输出合规用药与安全间隔期。</p>

          <div class="m-upload-row">
            <label class="m-upload-btn">
              📸 拍照 / 上传病叶图
              <input id="m-file-input" type="file" accept="image/*" hidden />
            </label>
            <button class="m-sample-btn" id="m-use-sample">🍓 加载白粉病演示图</button>
          </div>

          ${
            this.previewImgUrl
              ? `
            <div class="m-preview-box">
              <img src="${this.previewImgUrl}" alt="草莓病叶预览" />
              <div class="m-detect-tag">初筛结果：<strong>疑似草莓白粉病（置信度 91.4%）</strong> · ${this.previewLabel}</div>
            </div>

            <div class="m-questions">
              <div class="m-q">
                <div>1. 叶片背面或叶柄是否可见白色粉状霉层？</div>
                <div class="q-chips">
                  <button class="q-chip ${this.q1Answer === "yes" ? "sel" : ""}" data-q="1" data-v="yes">是，有白粉</button>
                  <button class="q-chip ${this.q1Answer === "no" ? "sel" : ""}" data-q="1" data-v="no">否，无白粉</button>
                </div>
              </div>
              <div class="m-q">
                <div>2. 近 3 天棚内湿度是否经常高于 80%（当前 ${snap.sensors.humidity}%RH）？</div>
                <div class="q-chips">
                  <button class="q-chip ${this.q2Answer === "yes" ? "sel" : ""}" data-q="2" data-v="yes">是，持续高湿</button>
                  <button class="q-chip ${this.q2Answer === "no" ? "sel" : ""}" data-q="2" data-v="no">否，较干燥</button>
                </div>
              </div>
            </div>
          `
              : `<div class="m-empty">请先拍照上传病叶图片，或点击上方「加载白粉病演示图」模拟第三幕。</div>`
          }

          ${
            this.previewImgUrl && bothAnswered
              ? confirmedPowdery
                ? `
                <div class="m-rx-card">
                  <div class="rx-title">✅ 确诊：草莓白粉病（非单纯晒伤/药害）</div>
                  <ul>
                    <li><strong>无公害用药</strong>：10% 苯醚甲环唑水分散粒剂 1500 倍液，或 25% 乙嘧酚悬浮剂 1200 倍液叶背均匀喷雾（避开花期强喷）。</li>
                    <li><strong>采摘安全间隔期</strong>：<strong>采摘前不少于 5 天</strong>（严格遵循《02_草莓高发病虫害诊治库》）。</li>
                    <li><strong>环境物理联动</strong>：需立即开启排风扇降湿至 60%RH 以下。</li>
                  </ul>
                  <button class="m-btn approve full" id="m-link-fan">🌀 立即联动开启 3D 排风扇降湿</button>
                  ${this.diagnosisFeedback ? `<div class="m-ok">${this.diagnosisFeedback}</div>` : ""}
                </div>
              `
                : `
                <div class="m-rx-card warn">
                  <div class="rx-title">🔎 排除典型白粉病</div>
                  <p>根据您的核实反馈，不建议按白粉病直接施药，避免盲目用药残留。建议补充叶面背面微距清晰图或排查炭疽病/叶斑病。</p>
                </div>
              `
              : ""
          }
        </div>
      </section>
    `;
  }

  private renderStatusTab(snap: GreenhouseSnapshot): string {
    return `
      <section class="m-section">
        <div class="m-card">
          <h3 class="m-title">实时环境传感器（${snap.growth_stage}）</h3>
          <div class="m-kv-grid">
            ${(Object.keys(CONTRACT.sensors) as SensorKey[])
              .map((k) => {
                const m = CONTRACT.sensors[k];
                return `<div class="m-kv"><span>${m.label}</span><strong>${snap.sensors[k]} ${m.unit}</strong></div>`;
              })
              .join("")}
          </div>
        </div>
        <div class="m-card">
          <h3 class="m-title">5 大设备当前状态</h3>
          <div class="m-kv-grid">
            ${(Object.keys(CONTRACT.devices) as DeviceId[])
              .map((id) => {
                const d = CONTRACT.devices[id];
                const st = snap.devices[id];
                return `<div class="m-kv"><span>${d.label}</span><strong>${st}</strong></div>`;
              })
              .join("")}
          </div>
        </div>
      </section>
    `;
  }

  private bindEvents(): void {
    this.root.querySelectorAll<HTMLButtonElement>("[data-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.activeTab = btn.dataset.tab as MobileTab;
        this.render(greenhouseClient.getSnapshot());
      });
    });

    const pinInput = this.root.querySelector<HTMLInputElement>("#m-pin-input");
    pinInput?.addEventListener("input", () => {
      this.pinValue = pinInput.value;
    });

    this.root.querySelectorAll<HTMLButtonElement>("[data-decide]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.id || "";
        const approved = btn.dataset.decide === "approve";
        const res = await greenhouseClient.decideApproval(id, approved, this.pinValue);
        this.approvalError = res.ok ? null : res.error || "操作失败";
        this.render(greenhouseClient.getSnapshot());
      });
    });

    const fileInput = this.root.querySelector<HTMLInputElement>("#m-file-input");
    fileInput?.addEventListener("change", () => {
      const file = fileInput.files?.[0];
      if (!file) return;
      this.previewImgUrl = URL.createObjectURL(file);
      this.previewLabel = file.name;
      this.q1Answer = null;
      this.q2Answer = null;
      this.diagnosisFeedback = null;
      this.render(greenhouseClient.getSnapshot());
    });

    this.root.querySelector("#m-use-sample")?.addEventListener("click", () => {
      // Built-in clean SVG sample leaf showing powdery mildew spots so Act 3 works out-of-the-box
      const svg = encodeURIComponent(
        `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200">
          <rect width="320" height="200" fill="#132018"/>
          <path d="M55,155 C75,55 190,25 265,65 C245,150 145,180 55,155 Z" fill="#2d6a3e" stroke="#4ade80" stroke-width="2"/>
          <path d="M60,152 Q155,95 258,68" stroke="#86efac" stroke-width="3" fill="none"/>
          <circle cx="135" cy="95" r="22" fill="#f8fafc" fill-opacity="0.72"/>
          <circle cx="188" cy="112" r="17" fill="#f8fafc" fill-opacity="0.68"/>
          <circle cx="165" cy="72" r="12" fill="#f8fafc" fill-opacity="0.65"/>
          <text x="16" y="26" fill="#cbd5e1" font-size="12" font-family="sans-serif">示例实拍占位图 · 01_powdery_mildew</text>
        </svg>`
      );
      this.previewImgUrl = `data:image/svg+xml;utf8,${svg}`;
      this.previewLabel = "01_powdery_mildew.jpg";
      this.q1Answer = null;
      this.q2Answer = null;
      this.diagnosisFeedback = null;
      this.render(greenhouseClient.getSnapshot());
    });

    this.root.querySelectorAll<HTMLButtonElement>("[data-q]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const q = btn.dataset.q;
        const v = btn.dataset.v as "yes" | "no";
        if (q === "1") this.q1Answer = v;
        if (q === "2") this.q2Answer = v;
        this.render(greenhouseClient.getSnapshot());
      });
    });

    this.root.querySelector("#m-link-fan")?.addEventListener("click", async () => {
      await greenhouseClient.requestDeviceControl(
        "exhaust_fan",
        "ON",
        "第三幕白粉病确诊后联动排风扇通风降湿",
        "ai"
      );
      this.diagnosisFeedback = "✓ 已通过 MCP 自动开启 3D 温室排风扇（exhaust_fan → ON），大屏扇叶已同步旋转！";
      this.render(greenhouseClient.getSnapshot());
    });
  }

  public destroy(): void {
    this.unsub?.();
  }
}
