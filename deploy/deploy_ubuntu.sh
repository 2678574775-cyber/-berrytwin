#!/usr/bin/env bash
set -euo pipefail

# BerryTwin (莓智控) — Safe Ubuntu ECS Deployment Script (Alibaba Cloud / Huawei Cloud)
# Checks port 80 first so existing websites on the server are NEVER overwritten.

WEB_ROOT="/var/www/berrytwin"
DIST_SRC="${1:-/tmp/berrytwin_dist}"
NGINX_SITE="/etc/nginx/sites-available/berrytwin"
NGINX_LINK="/etc/nginx/sites-enabled/berrytwin"

if ! command -v nginx >/dev/null 2>&1; then
  echo "[1/4] Installing Nginx..."
  sudo apt-get update -y
  sudo apt-get install -y nginx
fi

echo "[2/4] Deploying static build to ${WEB_ROOT}/dist ..."
sudo mkdir -p "${WEB_ROOT}/dist"
sudo rm -rf "${WEB_ROOT}/dist"/*
sudo cp -r "${DIST_SRC}"/* "${WEB_ROOT}/dist"/
sudo chown -R www-data:www-data "${WEB_ROOT}"
sudo find "${WEB_ROOT}" -type d -exec chmod 755 {} +
sudo find "${WEB_ROOT}" -type f -exec chmod 644 {} +

# Detect if port 80 is already bound by another active nginx site or service
LISTEN_PORT=80
if ss -tln | grep -qE ':80\b'; then
  if [ -f /etc/nginx/sites-enabled/default ] || ls /etc/nginx/sites-enabled/* >/dev/null 2>&1; then
    if ! grep -q "berrytwin" /etc/nginx/sites-enabled/* 2>/dev/null; then
      echo "[WARN] Detected existing site on port 80 -> deploying BerryTwin safely on port 8088!"
      LISTEN_PORT=8088
    fi
  else
    echo "[WARN] Non-Nginx service detected on port 80 -> deploying BerryTwin safely on port 8088!"
    LISTEN_PORT=8088
  fi
fi

echo "[3/4] Writing Nginx config on port ${LISTEN_PORT}..."
sudo tee "${NGINX_SITE}" >/dev/null <<EOF
server {
    listen ${LISTEN_PORT};
    server_name _;

    root ${WEB_ROOT}/dist;
    index index.html;

    gzip on;
    gzip_vary on;
    gzip_min_length 1024;
    gzip_types text/plain text/css application/javascript application/json image/svg+xml model/gltf-binary application/octet-stream;

    location /assets/ {
        expires 7d;
        add_header Cache-Control "public, immutable";
    }

    location /models/ {
        expires 1d;
        add_header Cache-Control "public";
    }

    location /api/ {
        proxy_pass http://127.0.0.1:8000/api/;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
    }

    location /ws/ {
        proxy_pass http://127.0.0.1:8000/ws/;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host \$host;
        proxy_read_timeout 86400s;
    }

    location /mcp {
        proxy_pass http://127.0.0.1:8000/mcp;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_buffering off;
        chunked_transfer_encoding on;
        proxy_read_timeout 3600s;
    }

    location / {
        try_files \$uri \$uri/ /index.html;
    }
}
EOF

sudo ln -sf "${NGINX_SITE}" "${NGINX_LINK}"
echo "[4/4] Testing & reloading Nginx..."
sudo nginx -t
sudo systemctl enable nginx
sudo systemctl reload nginx

echo "[OK] BerryTwin deployed! Access http://<SERVER_IP>:${LISTEN_PORT}/ and /mobile"
