# Shared settings for every script in this folder.
# Your own values go in infra/gcp/env.local.sh (git ignores it, so git pull never conflicts), for example:
#   export PROJECT_ID=bos-voiceos-471209
#   export GITHUB_REPO=nandhakumar-bos/bos
_HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
if [ -f "$_HERE/env.local.sh" ]; then source "$_HERE/env.local.sh"; fi
export PROJECT_ID="${PROJECT_ID:-your-gcp-project-id}"
export REGION="${REGION:-asia-south1}"                 # Mumbai: lowest latency for Indian users
export SERVICE="${SERVICE:-bos-api}"
export REPO="${REPO:-bos}"                              # Artifact Registry repository
export SQL_INSTANCE="${SQL_INSTANCE:-bos-pg}"
export SQL_TIER="${SQL_TIER:-db-f1-micro}"              # hackathon size; use db-custom-2-7680 for production
export DB_NAME="${DB_NAME:-bos}"
export DB_USER="${DB_USER:-bos}"
export RUN_SA="${RUN_SA:-bos-run}"                      # identity the API runs as
export DEPLOY_SA="${DEPLOY_SA:-bos-deploy}"             # identity GitHub Actions deploys as
export GITHUB_REPO="${GITHUB_REPO:-your-github-user/bos}"
export IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/${SERVICE}"
export SQL_CONN="${PROJECT_ID}:${REGION}:${SQL_INSTANCE}"

if [ "$PROJECT_ID" = "your-gcp-project-id" ]; then
  echo "Set PROJECT_ID first: put  export PROJECT_ID=your-project-id  in infra/gcp/env.local.sh, then source infra/gcp/env.sh again" >&2
fi
