import { greenhouseClient } from "../services/greenhouseClient";
import { TracePassport } from "../types";

export class TraceView {
  private root: HTMLElement;
  private timer: number | null = null;

  constructor(root: HTMLElement) {
    this.root = root;
    void this.loadAndRender();
    this.timer = window.setInterval(() => void this.loadAndRender(), 4000);
  }

  private async loadAndRender(): Promise<void> {
    const data = await greenhouseClient.fetchTracePassport();
    if (!data) return;
    this.render(data);
  }

  private render(t: TracePassport): void {
    const lock = t.pesticide_lock;
    const isLocked = Boolean(lock && lock.active);

    this.root.innerHTML = `
      <div class="trace-page">
        <div class="trace-shell">
          <header class="trace-header">
            <div>
              <div class="trace-badge-row">
                <span class="trace-pill verified">✓ 华为云 AgentArts 可信存证</span>
                <span class="trace-pill batch">批次 ${t.batch_id}</span>
              </div>
              <h1 class="trace-title">🍓 莓智控 · 精品草莓生长溯源护照</h1>
              <p class="trace-sub">${t.greenhouse_name} · ${t.growth_stage} · 更新于 ${t.updated_at}</p>
            </div>
            <div class="trace-nav">
              <a class="ui-pill-btn" href="/">3D 数字孪生</a>
              <a class="ui-pill-btn link" href="/mobile">农技/运营端</a>
            </div>
          </header>

          <section class="trace-hero ${isLocked ? "locked" : "safe"}">
            <div class="hero-icon">${isLocked ? "🛡️" : "✅"}</div>
            <div class="hero-content">
              ${
                isLocked && lock
                  ? `
                  <h2>安全间隔期数字锁定中（严禁现货采摘上市）</h2>
                  <p>该棚于 <strong>${lock.applied_at}</strong> 针对【${lock.disease}】执行合规低毒管护（${lock.pesticide}）。系统物理级禁止本批次鲜果作为今日现货上架，预计 <strong>${lock.unlock_date}</strong>（${lock.remaining_days} 天休药期满）自动解锁。</p>
                `
                  : `
                  <h2>农残安全间隔期合规 · 当前批次允许现摘上市</h2>
                  <p>当前未处于任何农药安全间隔期锁定状态，全周期温光水肥与 AI 护栏监控记录完整，符合精品鲜果直发准入标准。</p>
                `
              }
            </div>
          </section>

          <section class="trace-grid">
            <div class="trace-card">
              <span class="tk">日累积光量子（糖度核心）</span>
              <strong class="tv">${t.agronomy.dli_mol.toFixed(1)} / ${t.agronomy.dli_target_mol} mol</strong>
              <small class="ts">今日光合达标率 ${t.agronomy.dli_progress_pct.toFixed(0)}%</small>
            </div>
            <div class="trace-card">
              <span class="tk">蒸腾压差 VPD / 露点余量</span>
              <strong class="tv">${t.agronomy.vpd_kpa.toFixed(2)} kPa (${t.agronomy.vpd_status})</strong>
              <small class="ts">结露防病：${t.agronomy.condensation_risk}（+${t.agronomy.dew_margin_c.toFixed(1)}°C）</small>
            </div>
            <div class="trace-card">
              <span class="tk">棚内温湿度微气候</span>
              <strong class="tv">${t.sensors.temperature.toFixed(1)}°C · ${t.sensors.humidity.toFixed(0)}%RH</strong>
              <small class="ts">高架椰糠基质含水 ${t.sensors.soil_moisture.toFixed(1)}%</small>
            </div>
            <div class="trace-card">
              <span class="tk">基质水肥 EC / pH</span>
              <strong class="tv">${t.agronomy.ec_ms.toFixed(2)} mS/cm · pH ${t.agronomy.ph.toFixed(1)}</strong>
              <small class="ts">物理护栏已审核高风险指令 ${t.guardrail_blocks_count} 次</small>
            </div>
          </section>

          ${
            t.real_weather
              ? `<section class="trace-weather">🌦️ 产区气象实况存证：${t.real_weather.summary}</section>`
              : ""
          }

          <section class="trace-feed">
            <div class="trace-sec-head">
              <h3>📣 农场合规运营与透明动态墙（${t.published_posts.length}）</h3>
              <button class="ui-chip" id="trace-refresh">↻ 刷新数据</button>
            </div>
            ${
              t.published_posts.length === 0
                ? `<div class="m-empty">暂无已公开的产销动态。可在「手机端 → 📣 运营」生成并合规发布小红书/抖音/溯源卡片后在此实时展示。</div>`
                : t.published_posts
                    .map(
                      (p) => `
                  <article class="trace-post">
                    <div class="tp-head">
                      <span class="tp-plat">${p.platform_label}</span>
                      <span class="tp-mode ${p.sale_mode}">${p.sale_mode === "preorder" ? "期满预约模式" : "合规现货模式"}</span>
                      <span class="tp-time">${p.published_at || p.created_at}</span>
                    </div>
                    <pre class="tp-body">${p.content}</pre>
                  </article>
                `
                    )
                    .join("")
            }
          </section>
        </div>
      </div>
    `;

    this.root.querySelector("#trace-refresh")?.addEventListener("click", () => {
      void this.loadAndRender();
    });
  }

  public destroy(): void {
    if (this.timer !== null) window.clearInterval(this.timer);
  }
}
