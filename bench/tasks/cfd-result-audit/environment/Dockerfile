# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
# Agent image of the audit task: Python with numpy, scipy, pandas and matplotlib. No solver.
# Stage "base" has no task data (for our own trial runner, which mounts the input). The full image contains /app/input.
FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS base
ENV PYTHONUNBUFFERED=1 MPLBACKEND=Agg
COPY requirements.txt /opt/requirements.txt
RUN pip install -q --no-cache-dir --require-hashes --root-user-action=ignore -r /opt/requirements.txt
RUN useradd --uid 1000 --no-create-home --home-dir /app --shell /bin/bash agent \
 && mkdir -p /app/input /app/output && chown agent:agent /app /app/output
WORKDIR /app

FROM base
COPY input/ /app/input/
