# The JARVIS Brain Server as a container: an alternative to installing it with run.sh install and
# keeping it running with `ai service`. Two images, built from the repo root:
#
#   docker build -f docker/Dockerfile --target relay -t jarvis-server:relay .
#       No model engines: web UI, agents and tools run here, inference and embeddings go to the
#       Brain Server at JARVIS_RELAY_URL. For machines without a GPU.
#
#   docker build -f docker/Dockerfile --target gpu -t jarvis-server:gpu .
#       The Brain Server itself: llama.cpp (GGUF) with CUDA, embeddings (sentence-transformers on
#       CUDA torch) and, with WITH_IMAGES=1, stable-diffusion.cpp with CUDA. Needs an NVIDIA GPU and
#       the NVIDIA Container Toolkit on the host.
#
# Use docker/compose.relay.yml or docker/compose.gpu.yml (see guide/07-server.md#docker).

ARG CUDA_VERSION=12.6.3
ARG UBUNTU=ubuntu24.04

# ----------------------------------------------------------------------------------- relay
FROM python:3.12-slim AS relay

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 TQDM_DISABLE=1 PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/opt/jarvis/src

RUN apt-get update && apt-get install -y --no-install-recommends git curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/jarvis
COPY requirements.txt docker/requirements-relay.txt docker/
RUN pip install -r docker/requirements.txt -r docker/requirements-relay.txt

COPY . /opt/jarvis
RUN echo '{"server_hub": {"installed": true}, "client_link": {"installed": true}, "vector_memory": {"installed": true}, "gemini": {"installed": true}, "gemini_api": {"installed": true}, "gemini_vertex": {"installed": true}}' > installed_engines.json \
    && chmod -R a+rX /opt/jarvis && chmod +x docker/entrypoint.sh docker/ai && ln -s /opt/jarvis/docker/ai /usr/local/bin/ai

ENTRYPOINT ["/opt/jarvis/docker/entrypoint.sh"]
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python3 /opt/jarvis/docker/healthcheck.py

# ---------------------------------------------------------------- stable-diffusion.cpp (CUDA)
# Built from the patched sdist like run.sh install does (scripts/install_engines.py). Skipped
# (an empty wheel folder) unless WITH_IMAGES=1.
FROM nvidia/cuda:${CUDA_VERSION}-devel-${UBUNTU} AS sd-cpp
ARG WITH_IMAGES=0
ARG CUDA_ARCHITECTURES=89
ENV DEBIAN_FRONTEND=noninteractive PIP_NO_CACHE_DIR=1
RUN mkdir -p /wheels && if [ "$WITH_IMAGES" = "1" ]; then \
      apt-get update && apt-get install -y --no-install-recommends python3 python3-pip python3-venv \
          git cmake build-essential && rm -rf /var/lib/apt/lists/*; fi
COPY scripts/install_engines.py /build/install_engines.py
RUN if [ "$WITH_IMAGES" = "1" ]; then \
      cd /build && python3 -m venv /build/venv && /build/venv/bin/pip install --upgrade pip wheel scikit-build-core cmake \
      && SRC=$(/build/venv/bin/python -c "import sys, tempfile, install_engines as e; sys.stdout = sys.stderr; print(e.prepare_sd_cpp_source('', tempfile.mkdtemp()), file=sys.__stdout__)") \
      && CMAKE_ARGS="-DSD_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=${CUDA_ARCHITECTURES}" \
         /build/venv/bin/pip wheel --no-deps -w /wheels "$SRC"; fi

# ------------------------------------------------------------------------------------- gpu
FROM nvidia/cuda:${CUDA_VERSION}-runtime-${UBUNTU} AS gpu
ARG LLAMA_CPP_INDEX=cu124
ARG TORCH_INDEX=cu126

ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 TQDM_DISABLE=1 \
    PIP_NO_CACHE_DIR=1 PYTHONPATH=/opt/jarvis/src PATH=/opt/venv/bin:$PATH

RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv python3-pip \
        git curl ca-certificates libgomp1 \
    && rm -rf /var/lib/apt/lists/* && python3 -m venv /opt/venv && pip install --upgrade pip

WORKDIR /opt/jarvis
COPY requirements.txt docker/requirements-relay.txt docker/requirements-gpu.txt docker/
COPY scripts/install_engines.py /tmp/install_engines.py
RUN pip install --index-url https://download.pytorch.org/whl/${TORCH_INDEX} torch \
    && pip install -r docker/requirements.txt -r docker/requirements-relay.txt -r docker/requirements-gpu.txt \
    && LLAMA=$(python3 -c "import sys; sys.path.insert(0, '/tmp'); import install_engines as e; print(e.LLAMA_CPP_VERSION)") \
    && pip install --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/${LLAMA_CPP_INDEX} \
           --only-binary=llama-cpp-python "llama-cpp-python==${LLAMA}"

COPY --from=sd-cpp /wheels /tmp/wheels
RUN if ls /tmp/wheels/*.whl >/dev/null 2>&1; then pip install /tmp/wheels/*.whl pillow; fi && rm -rf /tmp/wheels

COPY . /opt/jarvis
RUN ENGINES='"server_hub": {"installed": true}, "client_link": {"installed": true}, "vector_memory": {"installed": true}, "gguf": {"installed": true}, "transformers": {"installed": true}, "gemini": {"installed": true}, "gemini_api": {"installed": true}, "gemini_vertex": {"installed": true}' \
    && if python3 -c "import importlib.metadata as m; m.version('stable_diffusion_cpp_python')" 2>/dev/null; then ENGINES="$ENGINES"', "sd_cpp": {"installed": true}'; fi \
    && echo "{$ENGINES}" > installed_engines.json \
    && chmod -R a+rX /opt/jarvis && chmod +x docker/entrypoint.sh docker/ai && ln -s /opt/jarvis/docker/ai /usr/local/bin/ai

ENTRYPOINT ["/opt/jarvis/docker/entrypoint.sh"]
HEALTHCHECK --interval=30s --timeout=10s --start-period=120s --retries=3 \
    CMD python3 /opt/jarvis/docker/healthcheck.py
