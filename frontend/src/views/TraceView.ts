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
      <div class="trace-page dji-light">
        <div class="trace-announce">
          <span>BERRYTWIN QUALITY PASSPORT · 批次 ${t.batch_id} 实时数字化溯源存证中</span>
        </div>

        <header class="trace-navbar">
          <div class="trace-nav-inner">
            <div class="trace-brand">
              <span class="trace-logo">BERRYTWIN</span>
              <span class="trace-care-tag">TRACE</span>
            </div>
            <div class="trace-nav">
              <a class="dji-outline-pill" href="/">3D 数字孪生</a>
              <a class="dji-blue-pill" href="/mobile">农技与运营端</a>
            </div>
          </div>
        </header>

        <main class="trace-shell">
          <section class="trace-title-band">
            <div class="dji-tier-eyebrow">FLAGSHIP GREENHOUSE · ${t.batch_id}</div>
            <h1 class="trace-title">莓智控 · 精品草莓可信生长溯源护照</h1>
            <p class="trace-sub">${t.greenhouse_name} · ${t.growth_stage} · 更新于 ${t.updated_at}</p>
          </section>

          <section class="trace-hero ${isLocked ? "locked" : "safe"}">
            <div class="hero-status-code">${isLocked ? "LOCKED" : "VERIFIED"}</div>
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

          <section class="trace-spec-band">
            <div class="trace-spec-col">
              <div class="spec-val">${t.agronomy.dli_mol.toFixed(1)}<span class="spec-unit"> mol</span></div>
              <div class="spec-cap">日累积光量子（目标 ${t.agronomy.dli_target_mol} · 达标 ${t.agronomy.dli_progress_pct.toFixed(0)}%）</div>
            </div>
            <div class="trace-spec-col">
              <div class="spec-val">${t.agronomy.vpd_kpa.toFixed(2)}<span class="spec-unit"> kPa</span></div>
              <div class="spec-cap">蒸腾压差 VPD（${t.agronomy.vpd_status} · 结露 ${t.agronomy.condensation_risk}）</div>
            </div>
            <div class="trace-spec-col">
              <div class="spec-val">${t.sensors.temperature.toFixed(1)}°C / ${t.sensors.humidity.toFixed(0)}%</div>
              <div class="spec-cap">棚内温湿度微气候 · 基质含水 ${t.sensors.soil_moisture.toFixed(1)}%</div>
            </div>
            <div class="trace-spec-col">
              <div class="spec-val">${t.agronomy.ec_ms.toFixed(2)} / ${t.agronomy.ph.toFixed(1)}</div>
              <div class="spec-cap">基质水肥 EC/pH · 物理护栏审核 ${t.guardrail_blocks_count} 次</div>
            </div>
          </section>

          ${
            t.real_weather
              ? `<section class="trace-weather">METEOROLOGY · 产区气象实况存证：${t.real_weather.summary}</section>`
              : ""
          }

          <section class="trace-feed">
            <div class="trace-sec-head">
              <div>
                <div class="dji-tier-eyebrow">TRANSPARENCY LOG</div>
                <h3>农场合规运营与透明动态墙（${t.published_posts.length}）</h3>
              </div>
              <button class="dji-outline-pill sm" id="trace-refresh">刷新数据</button>
            </div>
            ${
              t.published_posts.length === 0
                ? `<div class="m-empty">暂无已公开的产销动态。可在「手机端 → 运营」生成并发布文案后在此实时展示。</div>`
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
        </main>

        <footer class="trace-footer">
          <div class="trace-footer-inner">
            <span>BERRYTWIN · HUAWEI CLOUD AGENTARTS</span>
            <span>物理安全护栏与农残间隔期双闭环存证系统</span>
          </div>
        </footer>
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
