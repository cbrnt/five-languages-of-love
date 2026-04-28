#!/bin/bash
set -e

# 1. Install Docker
curl -fsSL https://get.docker.com | sh
systemctl enable docker

# 2. Start app stack without SSL termination
docker compose up -d postgres redis bot celery_worker celery_beat

# 3. Start nginx on port 80 only for ACME challenge
NGINX_CONFIG=nginx-init.conf docker compose up -d nginx

# 4. Get SSL cert through webroot (replace YOUR_DOMAIN and YOUR_EMAIL)
docker compose run --rm certbot certonly --webroot \
  -w /var/www/certbot \
  -d cbrnt.tech \
  --email cbrnt@yandex.ru \
  --agree-tos \
  --non-interactive

# 5. Restart nginx with HTTPS config after cert issuance
docker compose up -d nginx

# 6. Run migrations
docker compose exec bot alembic upgrade head

# 7. Register webhook
BOT_TOKEN=$(grep BOT_TOKEN .env | cut -d= -f2)
WEBHOOK_URL=$(grep WEBHOOK_URL .env | cut -d= -f2)
WEBHOOK_SECRET=$(grep WEBHOOK_SECRET .env | cut -d= -f2)
curl -s "https://api.telegram.org/bot${BOT_TOKEN}/setWebhook" \
  -d "url=${WEBHOOK_URL}" \
  -d "secret_token=${WEBHOOK_SECRET}"

echo "Done! Bot is live."
