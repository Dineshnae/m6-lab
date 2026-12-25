# M6 Lab benchmark, verifier image: Python with numpy, scipy and pandas only.
# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
# A task's tests/Dockerfile starts FROM this image and copies its grader to /tests.
FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
COPY requirements.txt /opt/requirements.txt
RUN pip install -q --no-cache-dir --require-hashes --root-user-action=ignore -r /opt/requirements.txt
WORKDIR /tests
