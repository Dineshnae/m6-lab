# .github/workflows/container.yml builds this image on GitHub and runs all tests in it. Our own test machine is Ubuntu 24.04 without a container.
# Post-processing, reports, surrogate and tests. No flow solver: env/setup_vm.sh installs those on an Ubuntu machine.
#   docker build -t m6-lab . && docker run --rm m6-lab                      runs all tests
#   docker run --rm -p 8765:8765 m6-lab python -m http.server 8765 -d app    the web app on http://localhost:8765/
FROM node:26-bookworm-slim AS node

FROM python:3.12-slim-bookworm
COPY --from=node /usr/local/bin/node /usr/local/bin/node
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libxrender1 libxext6 libgomp1 libatomic1 && rm -rf /var/lib/apt/lists/*
WORKDIR /m6lab
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN pip install --no-cache-dir --no-deps -e .
ENV MPLBACKEND=Agg PYTHONDONTWRITEBYTECODE=1
CMD ["bash", "run_tests.sh"]
