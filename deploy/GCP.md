# Deploying to Google Cloud

Two options. **A** is one Linux VM running the whole stack with Docker Compose, and it is the only option that can also run your own LLM. **B** is serverless Cloud Run with a managed database.

Both need the [gcloud CLI](https://cloud.google.com/sdk/docs/install) and a project with billing enabled:

```bash
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
```

## A. Compute Engine VM + Docker Compose

```bash
# 1. A Debian VM. e2-small is enough for the app; use e2-standard-4 (16 GB RAM)
#    or a GPU machine if you also run an LLM with Ollama.
gcloud compute instances create clinic-bot \
  --zone=europe-west3-a --machine-type=e2-small \
  --image-family=debian-12 --image-project=debian-cloud \
  --boot-disk-size=30GB --tags=web

# 2. Open ports 80 and 443 (Caddy needs both to get the HTTPS certificate)
gcloud compute firewall-rules create clinic-web --allow=tcp:80,tcp:443 --target-tags=web

# 3. Reserve the IP so it survives restarts, then point your domain's A record at it
gcloud compute addresses create clinic-ip --region=europe-west3 \
  --addresses="$(gcloud compute instances describe clinic-bot --zone=europe-west3-a \
     --format='get(networkInterfaces[0].accessConfigs[0].natIP)')"

# 4. Log in to the VM
gcloud compute ssh clinic-bot --zone=europe-west3-a
```

On the VM:

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER && newgrp docker

git clone https://github.com/<you>/clinic-assistant.git && cd clinic-assistant
cp .env.example .env && nano .env      # PUBLIC_URL=https://<domain>, DOMAIN=<domain>, TELEGRAM_BOT_TOKEN, passwords

docker compose --profile https up -d --build
docker compose logs -f app             # look for "Telegram webhook set to https://<domain>/telegram/webhook"
```

### Running your own LLM on the VM

```bash
docker compose --profile https --profile local-llm up -d
docker compose exec ollama ollama pull qwen2.5:7b
# in .env:  LLM_BASE_URL=http://ollama:11434/v1  LLM_API_KEY=ollama  LLM_MODEL=qwen2.5:7b
docker compose up -d app               # restart the app with the new settings
```

A 7B model needs about 8 GB of RAM. On CPU it answers in a few seconds; a GPU VM (for example `g2-standard-4` with an L4) makes it near-instant.

### Updating

```bash
git pull && docker compose --profile https up -d --build
```

## B. Cloud Run (serverless)

Cloud Run gives you HTTPS automatically. Containers there have no lasting disk, so the database must be outside: Cloud SQL for PostgreSQL, or any hosted PostgreSQL.

```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com

# Builds the Dockerfile with Cloud Build and deploys it
gcloud run deploy clinic-assistant --source . --region=europe-west3 --allow-unauthenticated \
  --min-instances=0 --max-instances=3 \
  --set-env-vars="TELEGRAM_MODE=webhook,CLINIC_NAME=VIVAMED CENTER" \
  --set-env-vars="DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@HOST:5432/DB"
```

The command prints the service URL. Set it as `PUBLIC_URL` and redeploy, so the app registers its Telegram webhook at that address:

```bash
gcloud run services update clinic-assistant --region=europe-west3 \
  --update-env-vars="PUBLIC_URL=https://clinic-assistant-xxxxx.europe-west3.run.app"
```

Put secrets (bot token, Meta token, Odoo key) in Secret Manager rather than in plain environment variables:

```bash
printf '%s' "$TELEGRAM_BOT_TOKEN" | gcloud secrets create telegram-bot-token --data-file=-
gcloud run services update clinic-assistant --region=europe-west3 \
  --update-secrets="TELEGRAM_BOT_TOKEN=telegram-bot-token:latest"
```

The service account Cloud Run uses needs the **Secret Manager Secret Accessor** role on that secret.
