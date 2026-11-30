import { greenhouseClient } from "../services/greenhouseClient";
import { ChatMessage, CONTRACT, DeviceId, GreenhouseSnapshot, SensorKey } from "../types";

type MobileTab = "chat" | "approvals" | "diagnosis" | "status";

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatMessageHtml(text: string): string {
  const escaped = escapeHtml(text);
  return escaped
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\n/g, "<br>");
}

export class MobileView {
  private root: HTMLElement;
  private unsub: (() => void) | null = null;
  private activeTab: MobileTab = "chat";

  // Persistent AI chat timeline
  private messages: ChatMessage[] = [
    {
      id: "welcome",
      role: "assistant",
      time: new Date().toLocaleTimeString("zh-CN", { hour12: false }),
      provider_label: "草莓智控助手 · AgentArts Ready",
      content:
        "您好！我是**莓智控 AI 农艺助手**。\n我可以实时解读温室微气候（VPD、露点结露余量、DLI 光量子），也可以帮您控制 3D 大棚设备——高风险动作（顶窗、暖风、滴灌）会自动触发物理级安全护栏审批。",
    },
  ];
  private isSending = false;

  // Interactive Act 3 diagnosis state
  private previewImgUrl: string | null = null;
  private previewLabel: string | null = null;
  private q1Answer: "yes" | "no" | null = null;
  private q2Answer: "yes" | "no" | null = null;
  private diagnosisFeedback: string | null = null;
  private approvalError: string | null = null;
  private pinValue = "1234";

  constructor(root: HTMLElement) {
    this.root = root;
    this.mountPersistentShell();
    this.bindStaticEvents();
    this.renderChatMessages();
    this.unsub = greenhouseClient.subscribe((snap) => this.onSnapshot(snap));
  }

  private mountPersistentShell(): void {
    this.root.innerHTML = `
      <div class="mobile-shell">
        <header class="mobile-header">
          <div class="m-brand">
            <div class="m-brand-top">
              <span class="m-brand-title">🍓 莓智控 · 农技端</span>
              <span class="m-aa-chip" id="m-agentarts-chip">本地农艺引擎</span>
            </div>
            <small id="m-header-sub">现蕾开花期 · 跨端实时同步</small>
          </div>
          <a class="m-pc-btn" href="/">3D 大屏</a>
        </header>

        <main class="mobile-body">
          <!-- Tab 1: AI Q&A Chat (Default, DOM never wiped on 1Hz tick) -->
          <section class="m-tab-pane active" id="tab-chat">
            <div class="m-chat-context" id="m-chat-context">
              现蕾开花期 · 21.5°C · 62%RH · VPD 0.96kPa
            </div>
            <div class="m-chat-messages" id="m-chat-messages"></div>
            <div class="m-quick-prompts" id="m-quick-prompts">
              <button class="m-qprompt" data-prompt="当前棚况与 VPD、结露风险如何？">📊 当前棚况与VPD</button>
              <button class="m-qprompt" data-prompt="帮我打开补光灯">💡 开启补光灯</button>
              <button class="m-qprompt" data-prompt="帮我打开顶窗">🪟 申请开顶窗(测护栏)</button>
              <button class="m-qprompt" data-prompt="帮我排查结露与白粉病风险">🩺 排查病害风险</button>
            </div>
            <form class="m-chat-composer" id="m-chat-form">
              <input
                id="m-chat-input"
                type="text"
                placeholder="向 BerryTwin / AgentArts 提问或下达控制指令..."
                autocomplete="off"
              />
              <button class="m-send-btn" id="m-chat-send" type="submit">发送</button>
            </form>
          </section>

          <!-- Tab 2: Physical Guardrail Approvals (PIN input kept persistent!) -->
          <section class="m-tab-pane" id="tab-approvals">
            <div class="m-section">
              <div class="m-pin-bar">
                <label for="m-pin-input">管理员操作 PIN</label>
                <input id="m-pin-input" type="password" value="${this.pinValue}" placeholder="默认 1234" />
              </div>
              <div id="m-approval-error" class="m-err hidden"></div>
              <div id="m-approval-list"></div>
            </div>
          </section>

          <!-- Tab 3: Multimodal Diagnosis -->
          <section class="m-tab-pane" id="tab-diagnosis">
            <div class="m-section" id="m-diagnosis-content"></div>
          </section>

          <!-- Tab 4: Greenhouse Live Status & Agronomy -->
          <section class="m-tab-pane" id="tab-status">
            <div class="m-section" id="m-status-content"></div>
          </section>
        </main>

        <nav class="mobile-tabbar">
          <button class="m-tab active" data-tab="chat">💬 AI 问答</button>
          <button class="m-tab" data-tab="approvals">
            🛡️ 安全审批 <em class="m-badge hidden" id="m-pending-badge">0</em>
          </button>
          <button class="m-tab" data-tab="diagnosis">📷 看图诊病</button>
          <button class="m-tab" data-tab="status">📊 棚况速览</button>
        </nav>
      </div>
    `;
  }

  private bindStaticEvents(): void {
    this.root.querySelectorAll<HTMLButtonElement>("[data-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.switchTab(btn.dataset.tab as MobileTab);
      });
    });

    const pinInput = this.root.querySelector<HTMLInputElement>("#m-pin-input");
    pinInput?.addEventListener("input", () => {
      this.pinValue = pinInput.value;
    });

    this.root.querySelector("#m-chat-form")?.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const input = this.root.querySelector<HTMLInputElement>("#m-chat-input");
      const val = input?.value.trim() || "";
      if (!val || this.isSending) return;
      if (input) input.value = "";
      void this.handleSendMessage(val);
    });

    this.root.querySelectorAll<HTMLButtonElement>("[data-prompt]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const prompt = btn.dataset.prompt || "";
        if (!prompt || this.isSending) return;
        void this.handleSendMessage(prompt);
      });
    });

    // Event delegation inside #m-approval-list so dynamic buttons work seamlessly
    this.root.querySelector("#m-approval-list")?.addEventListener("click", async (ev) => {
      const target = (ev.target as HTMLElement).closest<HTMLButtonElement>("[data-decide]");
      if (!target) return;
      const id = target.dataset.id || "";
      const approved = target.dataset.decide === "approve";
      const res = await greenhouseClient.decideApproval(id, approved, this.pinValue);
      this.approvalError = res.ok ? null : res.error || "操作失败";
      this.renderApprovalsList(greenhouseClient.getSnapshot());
    });

    // Event delegation inside #m-chat-messages for clicking approval action pills
    this.root.querySelector("#m-chat-messages")?.addEventListener("click", (ev) => {
      const jump = (ev.target as HTMLElement).closest<HTMLElement>("[data-jump-approvals]");
      if (jump) {
        this.switchTab("approvals");
      }
    });

    this.renderDiagnosisContent(greenhouseClient.getSnapshot());
  }

  private switchTab(tab: MobileTab): void {
    this.activeTab = tab;
    this.root.querySelectorAll<HTMLButtonElement>(".m-tab").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === tab);
    });
    (["chat", "approvals", "diagnosis", "status"] as MobileTab[]).forEach((t) => {
      this.root.querySelector(`#tab-${t}`)?.classList.toggle("active", t === tab);
    });
    const snap = greenhouseClient.getSnapshot();
    if (tab === "approvals") this.renderApprovalsList(snap);
    if (tab === "diagnosis") this.renderDiagnosisContent(snap);
    if (tab === "status") this.renderStatusContent(snap);
  }

  private async handleSendMessage(text: string): Promise<void> {
    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: text,
      time: new Date().toLocaleTimeString("zh-CN", { hour12: false }),
    };
    this.messages.push(userMsg);
    this.isSending = true;
    this.setComposerBusy(true);
    this.renderChatMessages(true);

    try {
      const res = await greenhouseClient.sendChatMessage(text, "mobile-h5");
      this.messages.push({
        id: `a-${Date.now()}`,
        role: "assistant",
        content: res.reply,
        time: res.time,
        provider_label: res.provider_label,
        actions: res.actions,
      });
    } catch {
      this.messages.push({
        id: `a-err-${Date.now()}`,
        role: "assistant",
        content: "请求暂未完成，请检查网络连接或稍后再试。",
        time: new Date().toLocaleTimeString("zh-CN", { hour12: false }),
        provider_label: "系统提示",
      });
    } finally {
      this.isSending = false;
      this.setComposerBusy(false);
      this.renderChatMessages(false);
    }
  }

  private setComposerBusy(busy: boolean): void {
    const btn = this.root.querySelector<HTMLButtonElement>("#m-chat-send");
    if (btn) {
      btn.disabled = busy;
      btn.textContent = busy ? "..." : "发送";
    }
  }

  private renderChatMessages(showTyping = false): void {
    const box = this.root.querySelector<HTMLElement>("#m-chat-messages");
    if (!box) return;

    const bubbles = this.messages
      .map((m) => {
        const actionsHtml =
          m.actions && m.actions.length > 0
            ? `<div class="m-chat-actions">${m.actions
                .map((a) =>
                  a.status === "EXECUTED"
                    ? `<span class="m-act-pill ok">✓ ${a.device_label} → ${a.action}</span>`
                    : `<button class="m-act-pill guard" type="button" data-jump-approvals="1">🛡️ 拦截工单 ${a.approval_id || ""} · 点此审批 →</button>`
                )
                .join("")}</div>`
            : "";

        return `
          <div class="m-bubble-row ${m.role}">
            <div class="m-bubble ${m.role}">
              ${
                m.role === "assistant" && m.provider_label
                  ? `<div class="m-bubble-head"><span>${escapeHtml(m.provider_label)}</span><span>${m.time}</span></div>`
                  : `<div class="m-bubble-head user"><span>${m.time}</span></div>`
              }
              <div class="m-bubble-body">${formatMessageHtml(m.content)}</div>
              ${actionsHtml}
            </div>
          </div>
        `;
      })
      .join("");

    const typingHtml = showTyping
      ? `<div class="m-bubble-row assistant"><div class="m-bubble assistant typing"><span></span><span></span><span></span></div></div>`
      : "";

    box.innerHTML = bubbles + typingHtml;
    box.scrollTop = box.scrollHeight;
  }

  private onSnapshot(snap: GreenhouseSnapshot): void {
    // 1. Update persistent header + chat context bar + AgentArts chip + badge
    const subEl = this.root.querySelector<HTMLElement>("#m-header-sub");
    if (subEl) {
      subEl.textContent = `${snap.growth_stage} · ${snap.mode === "live" ? "云端实时联机" : "跨端本地同步"}`;
    }

    const aaChip = this.root.querySelector<HTMLElement>("#m-agentarts-chip");
    if (aaChip) {
      aaChip.textContent = snap.agentarts_connected ? "AgentArts 已接入" : "本地农艺 · AgentArts 就绪";
      aaChip.className = `m-aa-chip ${snap.agentarts_connected ? "online" : ""}`;
    }

    const ctxEl = this.root.querySelector<HTMLElement>("#m-chat-context");
    if (ctxEl && snap.agronomy) {
      ctxEl.textContent = `${snap.growth_stage} · ${snap.sensors.temperature.toFixed(1)}°C · ${snap.sensors.humidity.toFixed(0)}%RH · VPD ${snap.agronomy.vpd_kpa.toFixed(2)}kPa (${snap.agronomy.vpd_status})`;
    }

    const pendingCount = snap.approvals.filter((a) => a.status === "PENDING").length;
    const badge = this.root.querySelector<HTMLElement>("#m-pending-badge");
    if (badge) {
      badge.textContent = String(pendingCount);
      badge.classList.toggle("hidden", pendingCount === 0);
    }

    // 2. Refresh active secondary tab cleanly without touching chat input or PIN input focus
    if (this.activeTab === "approvals") {
      this.renderApprovalsList(snap);
    } else if (this.activeTab === "status") {
      this.renderStatusContent(snap);
    } else if (this.activeTab === "diagnosis") {
      const humNote = this.root.querySelector<HTMLElement>("#m-diag-humidity");
      if (humNote) humNote.textContent = `${snap.sensors.humidity}%RH`;
    }
  }

  private renderApprovalsList(snap: GreenhouseSnapshot): void {
    const errEl = this.root.querySelector<HTMLElement>("#m-approval-error");
    if (errEl) {
      errEl.textContent = this.approvalError || "";
      errEl.classList.toggle("hidden", !this.approvalError);
    }

    const listEl = this.root.querySelector<HTMLElement>("#m-approval-list");
    if (!listEl) return;

    const pending = snap.approvals.filter((a) => a.status === "PENDING");
    const history = snap.approvals.filter((a) => a.status !== "PENDING");

    listEl.innerHTML = `
      <h3 class="m-title">待人工二次确认（${pending.length}）</h3>
      ${
        pending.length === 0
          ? `<div class="m-empty">
              <p>当前暂无被物理护栏拦截的高风险指令。</p>
              <small>可在 PC 大屏点击「顶窗 / 滴灌 / 暖风机」，或直接在「AI 问答」中输入“打开顶窗”触发护栏审批。</small>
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
          ? `<h3 class="m-title" style="margin-top:8px">近期审批记录</h3>` +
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
    `;
  }

  private renderDiagnosisContent(snap: GreenhouseSnapshot): void {
    const container = this.root.querySelector<HTMLElement>("#m-diagnosis-content");
    if (!container) return;

    const bothAnswered = this.q1Answer !== null && this.q2Answer !== null;
    const confirmedPowdery = this.q1Answer === "yes" && this.q2Answer === "yes";

    container.innerHTML = `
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
              <div>2. 近 3 天棚内湿度是否经常高于 80%（当前 <span id="m-diag-humidity">${snap.sensors.humidity}%RH</span>）？</div>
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
                <p>根据您的核实反馈，不建议按白粉病直接施药，避免盲目用药残留。建议补充叶面背面微距清晰图或排查炭疽病/蛇眼病。</p>
              </div>
            `
            : ""
        }
      </div>
    `;

    const fileInput = container.querySelector<HTMLInputElement>("#m-file-input");
    fileInput?.addEventListener("change", () => {
      const file = fileInput.files?.[0];
      if (!file) return;
      this.previewImgUrl = URL.createObjectURL(file);
      this.previewLabel = file.name;
      this.q1Answer = null;
      this.q2Answer = null;
      this.diagnosisFeedback = null;
      this.renderDiagnosisContent(greenhouseClient.getSnapshot());
    });

    container.querySelector("#m-use-sample")?.addEventListener("click", () => {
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
      this.renderDiagnosisContent(greenhouseClient.getSnapshot());
    });

    container.querySelectorAll<HTMLButtonElement>("[data-q]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const q = btn.dataset.q;
        const v = btn.dataset.v as "yes" | "no";
        if (q === "1") this.q1Answer = v;
        if (q === "2") this.q2Answer = v;
        this.renderDiagnosisContent(greenhouseClient.getSnapshot());
      });
    });

    container.querySelector("#m-link-fan")?.addEventListener("click", async () => {
      await greenhouseClient.requestDeviceControl(
        "exhaust_fan",
        "ON",
        "第三幕白粉病确诊后联动排风扇通风降湿",
        "ai"
      );
      this.diagnosisFeedback = "✓ 已通过 MCP 自动开启 3D 温室排风扇（exhaust_fan → ON），大屏扇叶已同步旋转！";
      this.renderDiagnosisContent(greenhouseClient.getSnapshot());
    });
  }

  private renderStatusContent(snap: GreenhouseSnapshot): void {
    const container = this.root.querySelector<HTMLElement>("#m-status-content");
    if (!container) return;
    const ag = snap.agronomy;

    container.innerHTML = `
      <div class="m-card">
        <h3 class="m-title">热力学与农艺指标（${snap.growth_stage}）</h3>
        <div class="m-kv-grid">
          <div class="m-kv"><span>VPD 蒸腾压差</span><strong>${ag.vpd_kpa.toFixed(2)} kPa (${ag.vpd_status})</strong></div>
          <div class="m-kv"><span>露点 / 结露余量</span><strong>${ag.dew_point_c.toFixed(1)}°C / +${ag.dew_margin_c.toFixed(1)}°C (${ag.condensation_risk})</strong></div>
          <div class="m-kv"><span>DLI 日光量子</span><strong>${ag.dli_mol.toFixed(1)} / ${ag.dli_target_mol} mol</strong></div>
          <div class="m-kv"><span>EC / pH · 功耗</span><strong>${ag.ec_ms.toFixed(2)} / ${ag.ph.toFixed(1)} · ${ag.power_kw.toFixed(2)}kW</strong></div>
        </div>
      </div>

      <div class="m-card">
        <h3 class="m-title">实时环境传感器</h3>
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
    `;
  }

  public destroy(): void {
    this.unsub?.();
  }
}
