#!/bin/bash
set -e

# 1. Install Docker
curl -fsSL https://get.docker.com | sh
systemctl enable docker

# 2. Get SSL cert (replace YOUR_DOMAIN and YOUR_EMAIL)
docker run --rm \
  -v $(pwd)/certbot_conf:/etc/letsencrypt \
  -v $(pwd)/certbot_www:/var/www/certbot \
  -p 80:80 \
  certbot/certbot certonly --standalone \
  -d YOUR_DOMAIN --email YOUR_EMAIL --agree-tos --non-interactive

# 3. Start services
docker compose up -d

# 4. Run migrations
docker compose exec bot alembic upgrade head

# 5. Register webhook
BOT_TOKEN=$(grep BOT_TOKEN .env | cut -d= -f2)
WEBHOOK_URL=$(grep WEBHOOK_URL .env | cut -d= -f2)
WEBHOOK_SECRET=$(grep WEBHOOK_SECRET .env | cut -d= -f2)
curl -s "https://api.telegram.org/bot${BOT_TOKEN}/setWebhook" \
  -d "url=${WEBHOOK_URL}" \
  -d "secret_token=${WEBHOOK_SECRET}"

echo "Done! Bot is live."
