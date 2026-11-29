# 部署指南（阿里云先跑通 · 华为云 ECS 一键平滑迁移）

本目录的配置文件与脚本**云厂商无关（Cloud-Agnostic）**，既可今天直接部署到你的 **阿里云 Ubuntu（`8.148.66.64`）**，后续拿到 **华为 ICT 大赛官方华为云代金券/ECS** 后也能 3 分钟原封不动迁移上线。

---

## 一、关于华为 ICT 大赛官方华为云资源

* 华为 ICT 创新赛在完成官方报名并审核通过后，组委会通常会向参赛团队发放**赛事专项华为云代金券**（可用于购买弹性云服务器 ECS、ModelArts / AgentArts 资源等），具体以所在赛区官方群和参赛通知为准。
* **建议策略**：今天先用现成的阿里云服务器把外网演示跑起来给队友看；等拿到华为云代金券后，用同一套 `deploy/` 脚本部署到华为云 ECS（赛前答辩架构全部统一在华为云上，最稳妥）。

---

## 二、Ubuntu 服务器一键部署步骤（阿里云 / 华为云通用）

### 方式 A：直接部署 Nginx + 静态产物（最轻量，1 分钟上线）

1. 在本地先打包前端（已打包好的产物位于 `frontend/dist/`）：
   ```powershell
   cd frontend
   npm run build
   ```
2. 上传 `frontend/dist` 与 `deploy/deploy_ubuntu.sh` 到服务器并执行（脚本会自动检测 `80` 端口是否已被占用，若被占用则自动改用 `8088`，绝不覆盖现有服务）：
   ```powershell
   scp -i "$HOME\.ssh\id_ed25519_berrytwin" -r frontend\dist root@8.148.66.64:/tmp/berrytwin_dist
   scp -i "$HOME\.ssh\id_ed25519_berrytwin" deploy\deploy_ubuntu.sh root@8.148.66.64:/tmp/deploy_ubuntu.sh
   ssh -i "$HOME\.ssh\id_ed25519_berrytwin" root@8.148.66.64 "chmod +x /tmp/deploy_ubuntu.sh && /tmp/deploy_ubuntu.sh /tmp/berrytwin_dist"
   ```

### 方式 B：Docker Compose 部署（适合后续迁移华为云 ECS）

```bash
docker compose -f deploy/docker-compose.yml up -d --build
```

---

## 三、云服务器安全组放行清单

* 无论阿里云还是华为云控制台，请在**安全组入方向规则**放行：
  * `TCP 80`（HTTP 主访问端口） / `TCP 443`（后续配 HTTPS 用）
  * `TCP 8088`（仅当服务器 `80` 端口已被其它网站占用时需放行）
  * `TCP 8000`（如需直接调试 P1 FastAPI 时开放，生产建议统一走 Nginx `/api/`、`/ws/`、`/mcp` 反代）
