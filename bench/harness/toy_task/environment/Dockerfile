# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
# Light stand-in for the real agent image (bench/images/agent): same user, same folders.
FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14
RUN useradd --uid 1000 --no-create-home --home-dir /app --shell /bin/bash agent \
 && mkdir -p /app/input /app/output && chown agent:agent /app /app/output
COPY input/ /app/input/
WORKDIR /app
