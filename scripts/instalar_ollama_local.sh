#!/usr/bin/env bash
# Instala Ollama en el HOME del usuario, SIN sudo, con las librerias CUDA
# incluidas en el propio tarball (la maquina NO tiene CUDA del sistema:
# `ldconfig -p | grep cudnn` no devuelve nada).
#
# Uso:  bash scripts/instalar_ollama_local.sh [modelo]
# Por defecto baja qwen2.5:3b (1.93 GB, entra entero en los 4 GB de VRAM).
#
# Para que el servidor lo use:
#   export OLLAMA_HOST=http://127.0.0.1:11434
#   export YACHAYBOT_AGENT_PROVIDER=ollama
#   export YACHAYBOT_AGENT_MODEL=qwen2.5:3b

set -euo pipefail

VERSION="v0.40.19"
MODELO="${1:-qwen2.5:3b}"
DESTINO="${HOME}/opt/ollama"
MODELOS="${HOME}/.ollama/models"
TARBALL="${HOME}/.cache/ollama/ollama-linux-amd64.tar.zst"
URL="https://github.com/ollama/ollama/releases/download/${VERSION}/ollama-linux-amd64.tar.zst"
LOG="${HOME}/.ollama/serve.log"

mkdir -p "${HOME}/.cache/ollama" "${HOME}/.ollama" "${MODELOS}"

if [ ! -x "${DESTINO}/bin/ollama" ]; then
  echo "[1/4] Descargando Ollama ${VERSION} (1.65 GB)..."
  curl -fL --retry 3 -o "${TARBALL}.part" "${URL}"
  mv "${TARBALL}.part" "${TARBALL}"
  echo "[2/4] Extrayendo en ${DESTINO}..."
  mkdir -p "${DESTINO}"
  tar --use-compress-program=unzstd -xf "${TARBALL}" -C "${DESTINO}"
else
  echo "[1/4] Ollama ya esta instalado en ${DESTINO}."
  echo "[2/4] Se omite la extraccion."
fi

export OLLAMA_MODELS="${MODELOS}"

if ! curl -sf --max-time 2 http://127.0.0.1:11434/api/version >/dev/null; then
  echo "[3/4] Levantando el servicio (log: ${LOG})..."
  nohup "${DESTINO}/bin/ollama" serve >"${LOG}" 2>&1 &
  for _ in $(seq 1 30); do
    if curl -sf --max-time 2 http://127.0.0.1:11434/api/version >/dev/null; then break; fi
    sleep 1
  done
  curl -sf --max-time 3 http://127.0.0.1:11434/api/version || {
    echo "El servicio no respondio. Log:"; tail -30 "${LOG}"; exit 1;
  }
else
  echo "[3/4] El servicio ya responde."
fi

echo "[4/4] Descargando el modelo ${MODELO}..."
"${DESTINO}/bin/ollama" pull "${MODELO}"

echo
echo "--- Estado ---"
"${DESTINO}/bin/ollama" list
echo
echo "GPU:"
nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader 2>/dev/null || echo "(nvidia-smi no disponible)"
echo
echo "Listo. Para usarlo en el servidor:"
echo "  export OLLAMA_HOST=http://127.0.0.1:11434"
echo "  export YACHAYBOT_AGENT_PROVIDER=ollama"
echo "  export YACHAYBOT_AGENT_MODEL=${MODELO}"
