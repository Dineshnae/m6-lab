# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
# Verifier image for Harbor. tests/hidden/reference.json must be put in place before the build; it is not published.
FROM m6bench/verifier:1
COPY . /tests/
RUN chmod +x /tests/test.sh
