#!/usr/bin/env bash
# ============================================================
#  TruthLens — Local Development Launcher
#  Usage:  chmod +x start.sh && ./start.sh
# ============================================================
set -e

ROOT="$(cd "$(dirname "$0")" && pwd)"
FRONTEND="$ROOT/frontend"
HOST_IP="${HOST_IP:-127.0.0.1}"

RED='\033[0;31m'; GREEN='\033[0;32m'; CYAN='\033[0;36m'; NC='\033[0m'
info()  { echo -e "${CYAN}[TruthLens]${NC} $*"; }
ok()    { echo -e "${GREEN}[✓]${NC} $*"; }

if [ ! -d "$FRONTEND/node_modules" ]; then
  info "Installing frontend dependencies…"
  (cd "$FRONTEND" && npm install --legacy-peer-deps)
fi

info "Starting FastAPI backend on http://$HOST_IP:8000"
(
  cd "$ROOT"
  python3 -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload 2>&1 | sed 's/^/[backend] /'
) &
BACKEND_PID=$!

sleep 2

info "Starting React frontend on http://$HOST_IP:3000"
(
  cd "$FRONTEND"
  npm start 2>&1 | sed 's/^/[frontend] /'
) &
FRONTEND_PID=$!

echo ""
echo -e "${GREEN}═══════════════════════════════════════════════${NC}"
echo -e "${GREEN}  TruthLens Local Development Running!${NC}"
echo -e "${GREEN}  Frontend: http://localhost:3000${NC}"
echo -e "${GREEN}  Backend : http://localhost:8000/health${NC}"
echo -e "${GREEN}═══════════════════════════════════════════════${NC}"
echo ""

trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit 0" INT TERM
wait
