# RepoGPT — Production Deployment & Operations Guide

This guide describes the complete production deployment architecture, AWS EC2 provisioning, security hardening, deployments, backups, and disaster recovery procedures for **RepoGPT** per §16 and §17 of the specification.

---

## 1. Architecture Overview

In production, RepoGPT runs as a multi-container stack orchestrated via Docker Compose:

```
[ Internet / Clients ]
         │
    HTTPS: 443 / HTTP: 80
         ▼
┌────────────────────────────────────────────────────────┐
│  Caddy Web Server & TLS Terminator (caddy:2-alpine)    │
│  - Automated Let's Encrypt / ZeroSSL TLS certificates   │
│  - Reverse Proxy /api/* → api:8000 with SSE streaming   │
│  - Static Asset Delivery for Frontend SPA (Vite / React)│
│  - Security headers (HSTS, CSP, X-Frame-Options, etc.) │
└───────────────────────┬────────────────────────────────┘
                        │ internal network (edge)
                        ▼
┌────────────────────────────────────────────────────────┐
│  RepoGPT FastAPI Application (repogpt-api, UID 10001)   │
│  - Read-only root filesystem, tmpfs on /tmp            │
│  - Dropped Linux capabilities (cap_drop: ALL)          │
│  - No new privileges security flag                     │
└───────────────┬────────────────────────┬───────────────┘
                │                        │
                ▼ internal network (data)▼
┌───────────────────────────────┐ ┌──────────────────────┐
│  Celery Worker (repogpt-worker)│ │ ChromaDB Vector Store│
│  - Ingestion, sync, review    │ │ - Local vector index │
└───────────────┬───────────────┘ └──────────────────────┘
                │
                ├────────────────────────┐
                ▼                        ▼
┌───────────────────────────────┐ ┌──────────────────────┐
│  MongoDB 8 (Metadata & State) │ │ Redis 7 (Cache/Queue)│
│  - Authenticated internal DB  │ │ - Password protected │
└───────────────────────────────┘ └──────────────────────┘
```

---

## 2. Infrastructure & Sizing Recommendations

### Recommended AWS EC2 Instances (Ubuntu 24.04 LTS)

| Instance Type | vCPU | RAM | Profile / Use Case | Cost Consideration |
|---|---|---|---|---|
| **`m7i-flex.large`** *(Recommended)* | 2 | 8 GB | Standard Full Stack (Local FastEmbed, Celery, Chroma, Mongo, Redis) | Free-tier eligible for new AWS accounts (credit-based); ~$0.0806/hr |
| **`c7i-flex.large`** | 2 | 4 GB | Balanced Stack (with 4 GB Swap enabled) | Cost-effective compute-optimized instance |
| **`t3.small`** | 2 | 2 GB | Lite Stack (Cloud embeddings: Gemini/OpenAI; 4 GB Swap) | Low burstable baseline |
| **`t2.micro` / `t3.micro`** | 1–2 | 1 GB | Minimal Demo / Lite (Swap required, API embeddings only) | Standard Free Tier; stop when idle |

> [!WARNING]
> **Cost Advisory:** Always stop EC2 instances when not in use during development and evaluation to preserve cloud credits and avoid unexpected charges.

---

## 3. AWS Network & Security Group Setup

Configure your AWS EC2 Security Group with the following inbound rules:

| Type | Protocol | Port Range | Source | Purpose |
|---|---|---|---|---|
| **SSH** | TCP | `22` | `YOUR_ADMIN_IP/32` | Secure administrative terminal access |
| **HTTP** | TCP | `80` | `0.0.0.0/0` | HTTP traffic (redirects to HTTPS via Caddy) |
| **HTTPS** | TCP | `443` | `0.0.0.0/0` | Secure web application traffic |

> [!IMPORTANT]
> **Never publish database ports (27017, 6379, 8000) to the public internet.** In production (`docker-compose.prod.yml`), all database and backend services communicate exclusively over internal Docker networks (`data` and `edge`).

---

## 4. Host Provisioning via Bootstrap Script

1. Launch an Ubuntu 24.04 LTS EC2 instance and attach an Elastic IP.
2. Connect to the instance:
   ```bash
   ssh -i your-key.pem ubuntu@YOUR_ELASTIC_IP
   ```
3. Run the bootstrap script (it can be run again safely):
   ```bash
   curl -fsSL https://raw.githubusercontent.com/hsinha2004/RepoGPT/main/deploy/ec2-bootstrap.sh -o ec2-bootstrap.sh
   sudo bash ec2-bootstrap.sh
   ```

The bootstrap script automatically:
- Installs unattended security updates, Docker Engine, Docker Compose, fail2ban, and UFW firewall.
- Allocates and mounts a 4 GB swap space (`/swapfile`).
- Creates a dedicated unprivileged user `repogpt` in the `docker` group.
- Sets up `/opt/repogpt` workspace and `/var/backups/repogpt`.

Any other Ubuntu 24.04 server works the same way, also with an ARM processor (for example Oracle Cloud Ampere): the images are built for `amd64` and `arm64`.

---

## 5. Application Deployment

### First-Time Deployment

1. Become the `repogpt` user and put the code into `/opt/repogpt`. The compose files, the scripts and the Mongo setup are read from there:
   ```bash
   sudo -iu repogpt
   git clone https://github.com/hsinha2004/RepoGPT.git /opt/repogpt
   cd /opt/repogpt
   ```
2. Create `.env`. The script writes the file itself, with random secrets, and prints the administrator password once:
   ```bash
   python3 scripts/generate_secrets.py
   chmod 600 .env
   ```
3. Set these values in `.env`. Put comments on their own lines: Docker takes text behind an empty value as the value.
   ```bash
   # Point the domain at this server first; Caddy then fetches the certificate by itself.
   DOMAIN=repogpt.example.com
   ACME_EMAIL=admin@example.com
   # Used in password reset emails and for the browser's cross-site check
   APP_BASE_URL=https://repogpt.example.com
   CORS_ORIGINS=https://repogpt.example.com
   # Only a server without a domain and certificate needs false here
   COOKIE_SECURE=true
   LLM_PROVIDER=gemini
   LLM_API_KEY=your-key
   # Optional: email account for "Forgot password?"
   SMTP_HOST=smtp.example.com
   SMTP_USER=...
   SMTP_PASSWORD=...
   SMTP_FROM="RepoGPT <noreply@example.com>"
   ```
4. Copy `.env` to a safe place outside the server. Without its `ENCRYPTION_KEY`, the GitHub tokens in a backup cannot be read again.
5. Start RepoGPT in one of two ways:
   - **Build on the server** (nothing else to set up; takes about 10 minutes and needs the swap space of the bootstrap script):
     ```bash
     docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
     ```
   - **Use images from GitHub**, built by the workflow in section 6. New packages on GitHub are private: make them public, or run `docker login ghcr.io` on the server first.
     ```bash
     bash deploy/deploy.sh v1.0.0
     ```

`deploy.sh` pulls the images, restarts the containers and waits until `/api/v1/health/ready` answers. If that does not happen within a few minutes, it starts the previous version again. The page is not reachable for some seconds during the restart.

### Updating

With the workflow of section 6, push a new version tag. By hand, on the server:
```bash
cd /opt/repogpt && git pull
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
docker compose exec api python -m app.scripts.reindex
```
The last command builds the search index again for repositories whose index was made by an older version. It prints `Nothing to do` when there are none. It reads the files stored on the server, so it needs no access to GitHub.

> [!IMPORTANT]
> **Upgrading from Chroma 0.5.15 (before December 2026):** the old server could not talk to RepoGPT's client, so the vectors were kept in a local folder instead. After this update, run the `reindex` command once. Until then the search finds exact words only and says so.

---

## 6. Continuous Deployment via GitHub Actions

The repository includes a production deployment workflow in `.github/workflows/deploy.yml`:
- Triggers on version tag pushes (`v*`) or manual workflow dispatch.
- Builds multi-arch Docker images (`linux/amd64`, `linux/arm64`) using Docker Buildx and pushes them to GitHub Container Registry (`ghcr.io`).
- Runs all tests first. Nothing is built or deployed when one fails.
- Connects to the server over SSH, checks out the same commit in `/opt/repogpt` and runs `deploy/deploy.sh <tag>`. Without the secret `EC2_HOST` it only builds the images.

### Required GitHub Repository Secrets
- `EC2_HOST`: Elastic IP or public DNS hostname of your EC2 instance.
- `EC2_USER`: Deploy user (`repogpt`).
- `EC2_SSH_KEY`: Private SSH key of the deploy user. Create a key pair with `ssh-keygen -t ed25519 -f deploy_key`, and add `deploy_key.pub` to `/home/repogpt/.ssh/authorized_keys` on the server.
- `EC2_KNOWN_HOSTS`: The server's own keys, so that the workflow notices a wrong server: the output of `ssh-keyscan YOUR_ELASTIC_IP`.

---

## 7. Backups and Disaster Recovery

### Automated Daily Backups

Add the backup script to root crontab:
```bash
sudo crontab -e
```
Add the following line to schedule backups daily at 02:00 UTC:
```cron
0 2 * * * bash /opt/repogpt/deploy/backup.sh >> /var/log/repogpt_backup.log 2>&1
```

The backup script:
- Writes to `/var/backups/repogpt/YYYYMMDD_HHMMSS/` (another folder: `BACKUP_DIR`). A folder that ends in `.incomplete` is a backup that failed.
- Saves the MongoDB database, the Chroma data and the stored repositories. Chroma is paused for the seconds its data is copied.
- Deletes backups older than 7 days.
- Copies the backup to an Amazon S3 bucket if `BACKUP_S3_BUCKET` is set and the `aws` command is installed.

The backup does not contain `.env`. Keep a copy of that file somewhere else (see section 5).

### Disaster Recovery & Restore Drill

On a new server, first do sections 4 and 5 with your saved `.env`. Then:
```bash
cd /opt/repogpt
bash deploy/restore.sh /var/backups/repogpt/20261012_020000
```
The script checks that the backup is complete and undamaged, asks for confirmation, stops RepoGPT, replaces the data, empties the cache, and starts RepoGPT again. Users have to sign in again only if their session is newer than the backup.

---

## 8. Alternative: Managed Database (MongoDB Atlas)

To use MongoDB Atlas instead of the self-hosted container:
1. In `.env`, set:
   ```bash
   MONGODB_URI=mongodb+srv://user:password@cluster.mongodb.net/repogpt?retryWrites=true&w=majority
   ```
2. In Atlas, add your EC2 Elastic IP to the IP Access List.
3. Leave the `mongo` container in place. The other containers wait for it at the start; it is simply not used.
4. Use the backups of Atlas: `deploy/backup.sh` saves only the database in the container.
