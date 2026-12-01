import { greenhouseClient } from "../services/greenhouseClient";
import {
  ChatMessage,
  CONTRACT,
  DeviceId,
  DiagnosisAnalyzeResult,
  DiagnosisConfirmResult,
  GreenhouseSnapshot,
  MarketingPost,
  SensorKey,
  VisualMetrics,
} from "../types";

type MobileTab = "chat" | "approvals" | "diagnosis" | "marketing" | "status";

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

async function extractVisualMetricsFromUrl(imgUrl: string): Promise<{
  metrics: VisualMetrics;
  resizedDataUrl?: string;
}> {
  const img = new Image();
  img.crossOrigin = "anonymous";
  await new Promise<void>((resolve, reject) => {
    img.onload = () => resolve();
    img.onerror = () => reject(new Error("Image load failed"));
    img.src = imgUrl;
  });

  const targetW = 128;
  const targetH = Math.max(64, Math.round((img.height / Math.max(1, img.width)) * targetW));
  const canvas = document.createElement("canvas");
  canvas.width = targetW;
  canvas.height = targetH;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    return {
      metrics: {
        green_ratio: 0,
        red_ratio: 0,
        white_on_green_ratio: 0,
        brown_spot_ratio: 0,
        brightness: 0.5,
        width: img.width,
        height: img.height,
      },
    };
  }
  ctx.drawImage(img, 0, 0, targetW, targetH);
  const data = ctx.getImageData(0, 0, targetW, targetH).data;

  let greenCnt = 0;
  let redCnt = 0;
  let whiteCnt = 0;
  let brownCnt = 0;
  let brightSum = 0;
  const total = targetW * targetH;

  for (let i = 0; i < data.length; i += 4) {
    const r = data[i];
    const g = data[i + 1];
    const b = data[i + 2];
    const maxC = Math.max(r, g, b);
    const minC = Math.min(r, g, b);
    brightSum += (r + g + b) / (3 * 255);

    if (g > r + 14 && g > b + 12 && g > 55) {
      greenCnt++;
    } else if (r > g + 35 && r > b + 35 && r > 90) {
      redCnt++;
    } else if (r > 195 && g > 195 && b > 195 && maxC - minC < 32) {
      whiteCnt++;
    } else if (r > 70 && r < 160 && g > 45 && g < 120 && b < 85 && r > b + 15) {
      brownCnt++;
    }
  }

  let resizedDataUrl: string | undefined;
  try {
    resizedDataUrl = canvas.toDataURL("image/jpeg", 0.72);
  } catch {
    resizedDataUrl = undefined;
  }

  return {
    metrics: {
      green_ratio: Number((greenCnt / total).toFixed(3)),
      red_ratio: Number((redCnt / total).toFixed(3)),
      white_on_green_ratio: Number((greenCnt > total * 0.05 ? whiteCnt / total : 0).toFixed(3)),
      brown_spot_ratio: Number((brownCnt / total).toFixed(3)),
      brightness: Number((brightSum / total).toFixed(3)),
      width: img.width,
      height: img.height,
    },
    resizedDataUrl,
  };
}

function drawSampleCanvasDataUrl(kind: "powdery" | "gray_mold" | "cup"): {
  url: string;
  name: string;
} {
  const c = document.createElement("canvas");
  c.width = 320;
  c.height = 200;
  const ctx = c.getContext("2d")!;

  if (kind === "cup") {
    // Non-strawberry desk + blue water bottle test sample (anti-fooling check)
    ctx.fillStyle = "#334155";
    ctx.fillRect(0, 0, 320, 200);
    ctx.fillStyle = "#1e293b";
    ctx.fillRect(0, 130, 320, 70);
    ctx.fillStyle = "#0284c7";
    ctx.fillRect(118, 42, 84, 118);
    ctx.fillStyle = "#38bdf8";
    ctx.fillRect(128, 22, 64, 22);
    ctx.fillStyle = "#e2e8f0";
    ctx.font = "13px sans-serif";
    ctx.fillText("桌面蓝色水杯（非草莓测试样本）", 54, 184);
    return { url: c.toDataURL("image/jpeg", 0.9), name: "blue_cup_non_strawberry.jpg" };
  }

  if (kind === "gray_mold") {
    ctx.fillStyle = "#142117";
    ctx.fillRect(0, 0, 320, 200);
    // Green leaves around calyx
    ctx.fillStyle = "#2b6e3f";
    ctx.beginPath();
    ctx.ellipse(95, 70, 56, 30, -0.4, 0, Math.PI * 2);
    ctx.fill();
    // Red strawberry fruit
    ctx.fillStyle = "#dc2626";
    ctx.beginPath();
    ctx.arc(170, 112, 54, 0, Math.PI * 2);
    ctx.fill();
    // Brownish-grey mold rot spots
    ctx.fillStyle = "#8c6b53";
    ctx.beginPath();
    ctx.arc(185, 118, 26, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#cbd5e1";
    ctx.font = "12px sans-serif";
    ctx.fillText("实拍采样 · 02_gray_mold.jpg", 14, 24);
    return { url: c.toDataURL("image/jpeg", 0.9), name: "02_gray_mold.jpg" };
  }

  // Powdery mildew strawberry leaf
  ctx.fillStyle = "#122016";
  ctx.fillRect(0, 0, 320, 200);
  ctx.fillStyle = "#2d7241";
  ctx.beginPath();
  ctx.ellipse(160, 105, 110, 62, -0.15, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = "#86efac";
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(64, 116);
  ctx.quadraticCurveTo(160, 98, 256, 86);
  ctx.stroke();
  // White powdery patches
  ctx.fillStyle = "rgba(248, 250, 252, 0.86)";
  [
    [130, 88, 22],
    [186, 112, 18],
    [164, 68, 14],
    [108, 116, 12],
  ].forEach(([cx, cy, r]) => {
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fill();
  });
  ctx.fillStyle = "#cbd5e1";
  ctx.font = "12px sans-serif";
  ctx.fillText("实拍采样 · 01_powdery_mildew.jpg", 14, 24);
  return { url: c.toDataURL("image/jpeg", 0.9), name: "01_powdery_mildew.jpg" };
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
      provider_label: "草莓智控助手 · AgentArts",
      content:
        "您好！我是**莓智控 AI 农艺助手**。\n我已接入华为云 AgentArts，可直接读取实时温湿度、VPD 与结露余量，并调度 3D 大棚设备（高风险设备自动触发安全审批工单）。",
    },
  ];
  private isSending = false;

  // Interactive Diagnosis state (real anti-fooling + AgentArts 2-turn)
  private diagSessionId = `diag-${Math.random().toString(36).slice(2, 8)}`;
  private previewImgUrl: string | null = null;
  private previewLabel: string | null = null;
  private diagAnalyzing = false;
  private diagAnalyzeRes: DiagnosisAnalyzeResult | null = null;
  private q1Answer: "yes" | "no" | null = null;
  private q2Answer: "yes" | "no" | null = null;
  private diagConfirming = false;
  private diagConfirmRes: DiagnosisConfirmResult | null = null;
  private phiFeedback: string | null = null;

  // Interactive Marketing Workshop state
  private mktPlatform: "xiaohongshu" | "douyin" | "ecommerce" = "xiaohongshu";
  private mktSaleMode: "spot" | "preorder" = "spot";
  private mktGenerating = false;
  private mktLatestPost: MarketingPost | null = null;
  private mktProviderLabel = "";
  private mktSanitizedWords: string[] = [];
  private mktPublishFeedback: string | null = null;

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
          <div class="m-header-actions">
            <a class="m-pc-btn" href="/trace" target="_blank" rel="noopener">溯源卡</a>
            <a class="m-pc-btn" href="/">3D 大屏</a>
          </div>
        </header>

        <main class="mobile-body">
          <!-- Tab 1: AI Q&A Chat -->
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

          <!-- Tab 2: Physical Guardrail Approvals -->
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

          <!-- Tab 3: Anti-Fooling Multimodal Diagnosis + PHI Lock -->
          <section class="m-tab-pane" id="tab-diagnosis">
            <div class="m-section" id="m-diagnosis-content"></div>
          </section>

          <!-- Tab 4: AI Production-to-Commerce Workshop -->
          <section class="m-tab-pane" id="tab-marketing">
            <div class="m-section" id="m-marketing-content"></div>
          </section>

          <!-- Tab 5: Greenhouse Live Status & Agronomy -->
          <section class="m-tab-pane" id="tab-status">
            <div class="m-section" id="m-status-content"></div>
          </section>
        </main>

        <nav class="mobile-tabbar">
          <button class="m-tab active" data-tab="chat">💬 问答</button>
          <button class="m-tab" data-tab="approvals">
            🛡️ 审批 <em class="m-badge hidden" id="m-pending-badge">0</em>
          </button>
          <button class="m-tab" data-tab="diagnosis">📷 诊病</button>
          <button class="m-tab" data-tab="marketing">📣 运营</button>
          <button class="m-tab" data-tab="status">📊 棚况</button>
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

    this.root.querySelector("#m-approval-list")?.addEventListener("click", async (ev) => {
      const target = (ev.target as HTMLElement).closest<HTMLButtonElement>("[data-decide]");
      if (!target) return;
      const id = target.dataset.id || "";
      const approved = target.dataset.decide === "approve";
      const res = await greenhouseClient.decideApproval(id, approved, this.pinValue);
      this.approvalError = res.ok ? null : res.error || "操作失败";
      this.renderApprovalsList(greenhouseClient.getSnapshot());
    });

    this.root.querySelector("#m-chat-messages")?.addEventListener("click", (ev) => {
      const jump = (ev.target as HTMLElement).closest<HTMLElement>("[data-jump-approvals]");
      if (jump) this.switchTab("approvals");
    });

    this.renderDiagnosisContent();
    this.renderMarketingContent(greenhouseClient.getSnapshot());
  }

  private switchTab(tab: MobileTab): void {
    this.activeTab = tab;
    this.root.querySelectorAll<HTMLButtonElement>(".m-tab").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === tab);
    });
    (["chat", "approvals", "diagnosis", "marketing", "status"] as MobileTab[]).forEach((t) => {
      this.root.querySelector(`#tab-${t}`)?.classList.toggle("active", t === tab);
    });
    const snap = greenhouseClient.getSnapshot();
    if (tab === "approvals") this.renderApprovalsList(snap);
    if (tab === "diagnosis") this.renderDiagnosisContent();
    if (tab === "marketing") this.renderMarketingContent(snap);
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
    const subEl = this.root.querySelector<HTMLElement>("#m-header-sub");
    if (subEl) {
      subEl.textContent = `${snap.growth_stage} · ${snap.mode === "live" ? "云端实时联机" : "跨端本地同步"}`;
    }

    const aaChip = this.root.querySelector<HTMLElement>("#m-agentarts-chip");
    if (aaChip) {
      aaChip.textContent = snap.agentarts_connected ? "AgentArts 已接入" : "本地农艺 · 就绪";
      aaChip.className = `m-aa-chip ${snap.agentarts_connected ? "online" : ""}`;
    }

    const ctxEl = this.root.querySelector<HTMLElement>("#m-chat-context");
    if (ctxEl && snap.agronomy) {
      const lockStr = snap.pesticide_lock?.active ? ` · 🛡️ 休药期锁${snap.pesticide_lock.remaining_days}天` : "";
      ctxEl.textContent = `${snap.growth_stage} · ${snap.sensors.temperature.toFixed(1)}°C · ${snap.sensors.humidity.toFixed(0)}%RH · VPD ${snap.agronomy.vpd_kpa.toFixed(2)}kPa${lockStr}`;
    }

    const pendingCount = snap.approvals.filter((a) => a.status === "PENDING").length;
    const badge = this.root.querySelector<HTMLElement>("#m-pending-badge");
    if (badge) {
      badge.textContent = String(pendingCount);
      badge.classList.toggle("hidden", pendingCount === 0);
    }

    if (this.activeTab === "approvals") {
      this.renderApprovalsList(snap);
    } else if (this.activeTab === "status") {
      this.renderStatusContent(snap);
    } else if (this.activeTab === "marketing") {
      const lockCard = this.root.querySelector<HTMLElement>("#m-phi-banner");
      if (lockCard) {
        const phi = snap.pesticide_lock;
        lockCard.className = `m-phi-banner ${phi?.active ? "locked" : "safe"}`;
        lockCard.innerHTML = phi?.active
          ? `<div><strong>🛡️ 安全间隔期锁激活中（${phi.disease} · 剩 ${phi.remaining_days} 天）</strong><small>解锁日 ${phi.unlock_date}｜严禁上架现货，仅允许生成期满预约</small></div><button class="ui-chip" id="m-clear-phi">解除锁</button>`
          : `<div><strong>✅ 当前无农残安全期限制</strong><small>可合规发布今日现摘现货或溯源预售文案</small></div>`;
        lockCard.querySelector("#m-clear-phi")?.addEventListener("click", async () => {
          await greenhouseClient.clearPesticideLock();
          this.renderMarketingContent(greenhouseClient.getSnapshot());
        });
      }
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
              <small>可在 PC 大屏点击「顶窗 / 滴灌 / 暖风机」，或直接在「💬 问答」中输入“打开顶窗”触发护栏审批。</small>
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

  private async runImageAnalysis(imgUrl: string, fileName: string): Promise<void> {
    this.previewImgUrl = imgUrl;
    this.previewLabel = fileName;
    this.diagSessionId = `diag-${Date.now().toString(36).slice(-6)}`;
    this.diagAnalyzing = true;
    this.diagAnalyzeRes = null;
    this.q1Answer = null;
    this.q2Answer = null;
    this.diagConfirmRes = null;
    this.phiFeedback = null;
    this.renderDiagnosisContent();

    try {
      const { metrics, resizedDataUrl } = await extractVisualMetricsFromUrl(imgUrl);
      this.diagAnalyzeRes = await greenhouseClient.analyzeDiagnosisImage(
        fileName,
        metrics,
        this.diagSessionId,
        resizedDataUrl
      );
    } catch {
      this.diagAnalyzeRes = {
        accepted: false,
        disease_suspected: null,
        confidence: 0,
        visual_summary: "图像解码失败",
        reply: "图像读取失败，请重新选择清晰的 jpg/png 图片。",
        questions: [],
        provider: "error",
        provider_label: "系统提示",
      };
    } finally {
      this.diagAnalyzing = false;
      this.renderDiagnosisContent();
    }
  }

  private renderDiagnosisContent(): void {
    const container = this.root.querySelector<HTMLElement>("#m-diagnosis-content");
    if (!container) return;

    const ar = this.diagAnalyzeRes;
    const bothAnswered = this.q1Answer !== null && this.q2Answer !== null;

    container.innerHTML = `
      <div class="m-card">
        <h3 class="m-title">真多模态防误诊 + 反问核实（工作流 C）</h3>
        <p class="m-desc">系统先做叶绿素/果实像素防蠢门禁检测，非草莓图像直接拒答；确认草莓后交由华为云 AgentArts 反问 2 题，核实无误才开药并锁定采摘安全间隔期。</p>

        <div class="m-upload-row">
          <label class="m-upload-btn">
            📸 拍照 / 相册选图
            <input id="m-file-input" type="file" accept="image/*" hidden />
          </label>
          <button class="m-sample-btn" id="m-sample-powdery">🍓 白粉病叶</button>
          <button class="m-sample-btn" id="m-sample-gray">🍂 灰霉病果</button>
          <button class="m-sample-btn warn" id="m-sample-cup">🥤 杂物测拒答</button>
        </div>

        ${
          this.previewImgUrl
            ? `
          <div class="m-preview-box">
            <img src="${this.previewImgUrl}" alt="上传图像预览" />
            <div class="m-detect-meta">${escapeHtml(this.previewLabel || "")} ${ar ? `· ${escapeHtml(ar.visual_summary)}` : ""}</div>
          </div>
        `
            : `<div class="m-empty">请上传任意照片（支持真实拍照、草莓病叶或水杯杂物图实测防蠢拒答）。</div>`
        }

        ${
          this.diagAnalyzing
            ? `<div class="m-loading-box">⏳ 正在提取图像植物光谱特征并调用华为云 AgentArts 进行首轮审视...</div>`
            : ""
        }

        ${
          ar && !ar.accepted
            ? `
          <div class="m-rx-card danger">
            <div class="rx-title">🚫 防误诊门禁已拒答 · ${escapeHtml(ar.provider_label)}</div>
            <div class="m-bubble-body">${formatMessageHtml(ar.reply)}</div>
          </div>
        `
            : ""
        }

        ${
          ar && ar.accepted
            ? `
          <div class="m-rx-card info">
            <div class="rx-title">🔍 ${escapeHtml(ar.provider_label)} · 首轮初筛（疑似${escapeHtml(ar.disease_suspected || "白粉病")}）</div>
            <div class="m-bubble-body">${formatMessageHtml(ar.reply)}</div>
          </div>

          <div class="m-questions">
            <div class="m-q">
              <div>1. ${escapeHtml(ar.questions[0] || "叶片背面或叶柄是否可见白色粉状霉层？")}</div>
              <div class="q-chips">
                <button class="q-chip ${this.q1Answer === "yes" ? "sel" : ""}" data-q="1" data-v="yes">✓ 是，符合</button>
                <button class="q-chip ${this.q1Answer === "no" ? "sel" : ""}" data-q="1" data-v="no">✕ 否，无此特征</button>
              </div>
            </div>
            <div class="m-q">
              <div>2. ${escapeHtml(ar.questions[1] || "近 3 天棚内湿度是否持续偏高？")}</div>
              <div class="q-chips">
                <button class="q-chip ${this.q2Answer === "yes" ? "sel" : ""}" data-q="2" data-v="yes">✓ 是，符合</button>
                <button class="q-chip ${this.q2Answer === "no" ? "sel" : ""}" data-q="2" data-v="no">✕ 否，不符</button>
              </div>
            </div>
            ${
              bothAnswered && !this.diagConfirmRes
                ? `<button class="m-btn approve full" id="m-submit-confirm" ${this.diagConfirming ? "disabled" : ""}>
                    ${this.diagConfirming ? "⏳ 正在由 AgentArts 生成最终处方并联动设备..." : "✅ 提交核实回答 → 获取合规处方与联动"}
                   </button>`
                : ""
            }
          </div>
        `
            : ""
        }

        ${
          this.diagConfirmRes
            ? `
          <div class="m-rx-card ${this.diagConfirmRes.confirmed ? "" : "warn"}">
            <div class="rx-title">
              ${this.diagConfirmRes.confirmed ? "✅ 确诊处置方案" : "🔎 已排除典型病害（防盲目施药）"} · ${escapeHtml(this.diagConfirmRes.provider_label)}
            </div>
            <div class="m-bubble-body">${formatMessageHtml(this.diagConfirmRes.reply)}</div>
            ${
              this.diagConfirmRes.actions.length > 0
                ? `<div class="m-chat-actions">${this.diagConfirmRes.actions
                    .map((a) => `<span class="m-act-pill ok">✓ 已联动 ${a.device_label} → ${a.action}</span>`)
                    .join("")}</div>`
                : ""
            }
            ${
              this.diagConfirmRes.confirmed
                ? `<button class="m-btn lock full" id="m-apply-phi">
                    💉 登记本次合规施药（锁死 ${this.diagConfirmRes.interval_days} 天安全间隔期禁止现货）
                   </button>`
                : ""
            }
            ${
              this.phiFeedback
                ? `<div class="m-ok">${this.phiFeedback} <button class="m-inline-link" id="m-goto-mkt">前往「📣 运营」测试现货拦截 →</button></div>`
                : ""
            }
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
      void this.runImageAnalysis(URL.createObjectURL(file), file.name);
    });

    container.querySelector("#m-sample-powdery")?.addEventListener("click", () => {
      const s = drawSampleCanvasDataUrl("powdery");
      void this.runImageAnalysis(s.url, s.name);
    });
    container.querySelector("#m-sample-gray")?.addEventListener("click", () => {
      const s = drawSampleCanvasDataUrl("gray_mold");
      void this.runImageAnalysis(s.url, s.name);
    });
    container.querySelector("#m-sample-cup")?.addEventListener("click", () => {
      const s = drawSampleCanvasDataUrl("cup");
      void this.runImageAnalysis(s.url, s.name);
    });

    container.querySelectorAll<HTMLButtonElement>("[data-q]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const q = btn.dataset.q;
        const v = btn.dataset.v as "yes" | "no";
        if (q === "1") this.q1Answer = v;
        if (q === "2") this.q2Answer = v;
        this.diagConfirmRes = null;
        this.renderDiagnosisContent();
      });
    });

    container.querySelector("#m-submit-confirm")?.addEventListener("click", async () => {
      if (!this.diagAnalyzeRes?.disease_suspected || !this.q1Answer || !this.q2Answer) return;
      this.diagConfirming = true;
      this.renderDiagnosisContent();
      try {
        this.diagConfirmRes = await greenhouseClient.confirmDiagnosis(
          this.diagSessionId,
          this.diagAnalyzeRes.disease_suspected,
          this.q1Answer,
          this.q2Answer
        );
      } finally {
        this.diagConfirming = false;
        this.renderDiagnosisContent();
      }
    });

    container.querySelector("#m-apply-phi")?.addEventListener("click", async () => {
      if (!this.diagConfirmRes) return;
      await greenhouseClient.applyPesticideLock(
        this.diagConfirmRes.disease,
        this.diagConfirmRes.recommended_pesticide || "10% 苯醚甲环唑 1500 倍液",
        this.diagConfirmRes.interval_days || 5
      );
      this.phiFeedback = `🛡️ 已登记【${this.diagConfirmRes.disease}】施药，激活 ${this.diagConfirmRes.interval_days} 天安全间隔期锁！`;
      this.renderDiagnosisContent();
    });

    container.querySelector("#m-goto-mkt")?.addEventListener("click", () => {
      this.switchTab("marketing");
    });
  }

  private renderMarketingContent(snap: GreenhouseSnapshot): void {
    const container = this.root.querySelector<HTMLElement>("#m-marketing-content");
    if (!container) return;
    const phi = snap.pesticide_lock;
    const posts = snap.marketing_posts || [];
    const activePost = this.mktLatestPost
      ? posts.find((p) => p.post_id === this.mktLatestPost?.post_id) || this.mktLatestPost
      : null;

    container.innerHTML = `
      <div class="m-card">
        <div class="t-head" style="margin-bottom:4px">
          <h3 class="m-title" style="margin:0">产销联动 AI 运营工坊（工作流 D）</h3>
          <a class="m-pc-btn" href="/trace" target="_blank" rel="noopener">🔗 溯源护照</a>
        </div>
        <p class="m-desc">读取大棚真实 DLI 光量子与 VPD 驱动小红书/抖音/电商内容生成，受「农残安全间隔期 + 广告法违禁词」双护栏硬约束。</p>

        <div class="m-phi-banner ${phi?.active ? "locked" : "safe"}" id="m-phi-banner">
          ${
            phi?.active
              ? `<div><strong>🛡️ 安全间隔期锁激活中（${phi.disease} · 剩 ${phi.remaining_days} 天）</strong><small>解锁日 ${phi.unlock_date}｜严禁上架现货，仅允许生成期满预约</small></div><button class="ui-chip" id="m-clear-phi">解除锁</button>`
              : `<div><strong>✅ 当前无农残安全期限制</strong><small>可合规发布今日现摘现货或溯源预售文案</small></div>`
          }
        </div>

        <div class="m-plat-row">
          <button class="q-chip ${this.mktPlatform === "xiaohongshu" ? "sel" : ""}" data-plat="xiaohongshu">📕 小红书</button>
          <button class="q-chip ${this.mktPlatform === "douyin" ? "sel" : ""}" data-plat="douyin">🎵 抖音口播</button>
          <button class="q-chip ${this.mktPlatform === "ecommerce" ? "sel" : ""}" data-plat="ecommerce">🛒 电商预售</button>
        </div>

        <div class="m-plat-row">
          <button class="q-chip ${this.mktSaleMode === "spot" ? "sel" : ""}" data-salemode="spot">📦 申请今日现摘现货</button>
          <button class="q-chip ${this.mktSaleMode === "preorder" ? "sel" : ""}" data-salemode="preorder">📅 期满预约模式</button>
        </div>

        <button class="m-btn approve full" id="m-gen-mkt" ${this.mktGenerating ? "disabled" : ""}>
          ${this.mktGenerating ? "⏳ 正在调用 AgentArts 读取棚况并校验双护栏..." : "✨ AgentArts 结合实时棚况生成文案"}
        </button>
      </div>

      ${
        activePost
          ? `
        <div class="m-card">
          <div class="t-head">
            <span class="t-id" style="color:var(--cyan)">${activePost.post_id} · ${activePost.platform_label}</span>
            <span class="t-status">${escapeHtml(this.mktProviderLabel || "合规草稿")}</span>
          </div>
          ${
            activePost.spot_blocked
              ? `<div class="m-guard-alert">🛡️ 产销护栏已拦截“今日现货”申请！因处于休药期内，已强制切换为「期满预约」文案。</div>`
              : ""
          }
          <div class="m-guard-pass">✓ 《广告法》违禁词审查通过${
            this.mktSanitizedWords.length > 0
              ? `（已自动净化 ${this.mktSanitizedWords.length} 处：${this.mktSanitizedWords.join("、")}）`
              : "（0 违规词）"
          }</div>
          <div class="m-draft-box">${formatMessageHtml(activePost.content)}</div>
          ${
            activePost.status === "DRAFT"
              ? `<button class="m-btn approve full" id="m-pub-mkt">🚀 审核放行并发布（同步至 /trace 溯源墙）</button>`
              : `<div class="m-ok">✅ 已发布于 ${activePost.published_at || activePost.created_at}！<a class="m-inline-link" href="/trace" target="_blank" rel="noopener">立即查看消费者溯源页 →</a></div>`
          }
          ${this.mktPublishFeedback ? `<div class="m-ok">${this.mktPublishFeedback}</div>` : ""}
        </div>
      `
          : ""
      }

      ${
        posts.length > 0
          ? `
        <div class="m-card">
          <h3 class="m-title">近期生成与发布记录（${posts.length}）</h3>
          ${posts
            .slice(0, 4)
            .map(
              (p) => `
            <div class="m-ticket resolved">
              <div class="t-head">
                <span>${p.post_id} · ${p.platform_label}（${p.sale_mode === "preorder" ? "预约" : "现货"}）</span>
                <span class="t-status">${p.status === "PUBLISHED" ? "已发布" : "草稿"}</span>
              </div>
              <small>${p.published_at || p.created_at}</small>
            </div>
          `
            )
            .join("")}
        </div>
      `
          : ""
      }
    `;

    container.querySelector("#m-clear-phi")?.addEventListener("click", async () => {
      await greenhouseClient.clearPesticideLock();
      this.renderMarketingContent(greenhouseClient.getSnapshot());
    });

    container.querySelectorAll<HTMLButtonElement>("[data-plat]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.mktPlatform = btn.dataset.plat as "xiaohongshu" | "douyin" | "ecommerce";
        this.renderMarketingContent(greenhouseClient.getSnapshot());
      });
    });

    container.querySelectorAll<HTMLButtonElement>("[data-salemode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.mktSaleMode = btn.dataset.salemode as "spot" | "preorder";
        this.renderMarketingContent(greenhouseClient.getSnapshot());
      });
    });

    container.querySelector("#m-gen-mkt")?.addEventListener("click", async () => {
      this.mktGenerating = true;
      this.mktPublishFeedback = null;
      this.renderMarketingContent(greenhouseClient.getSnapshot());
      try {
        const res = await greenhouseClient.generateMarketingPost(this.mktPlatform, this.mktSaleMode);
        this.mktLatestPost = res.post;
        this.mktProviderLabel = res.provider_label;
        this.mktSanitizedWords = res.guardrail.sanitized_words || [];
      } finally {
        this.mktGenerating = false;
        this.renderMarketingContent(greenhouseClient.getSnapshot());
      }
    });

    container.querySelector("#m-pub-mkt")?.addEventListener("click", async () => {
      if (!activePost) return;
      const res = await greenhouseClient.publishMarketingPost(activePost.post_id);
      if (res.ok && res.post) {
        this.mktLatestPost = res.post;
        this.mktPublishFeedback = res.webhook_sent
          ? "✓ 已通过 Webhook 真发至外部社群/平台，并同步溯源墙！"
          : "✓ 已审核通过并上线至消费者溯源动态墙（/trace）！";
      } else {
        this.mktPublishFeedback = `❌ ${res.error || "发布拦截"}`;
      }
      this.renderMarketingContent(greenhouseClient.getSnapshot());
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
