# No "syntax=" line: that would download an external BuildKit frontend.
# M6 Lab benchmark, agent image: OpenFOAM v2606, HiSA, Python 3.12.
# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
#
# Build with ../build_images.sh. The HiSA source is a named build context called hisa_src. It must be HiSA at commit
# f6171c155412d43b57260fe52811579e618d3d05 (tag validated-v2606), for example
#   --build-context hisa_src=/path/to/hisa
#   --build-context "hisa_src=https://gitlab.com/hisa/hisa.git#f6171c155412d43b57260fe52811579e618d3d05"

FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09 AS base
ENV DEBIAN_FRONTEND=noninteractive
ARG OF_PKG=2606.0~rc2-1
RUN echo 'APT::Install-Recommends "false";' > /etc/apt/apt.conf.d/99-m6
# Repository key: fetched in a throw-away stage, checked against the fingerprint used on the project's CFD machine.
FROM base AS key
RUN apt-get update -q && apt-get install -y -q ca-certificates curl gpg \
 && curl -fsSL https://dl.openfoam.com/pubkey.gpg | gpg --dearmor > /openfoam.gpg \
 && gpg --show-keys --with-colons /openfoam.gpg | grep -q '^fpr:::::::::DC93C096174122E256DA24063386DD74948D208F:'

FROM base AS foam
COPY --from=key /openfoam.gpg /etc/apt/keyrings/openfoam.gpg
# ca-certificates is needed for the https repository. The tools and source packages keep #calc, #codeStream and coded
# boundary conditions working; the much larger openfoam2606-dev set is used only in the build stage.
RUN apt-get update -q && apt-get install -y -q ca-certificates \
 && echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/openfoam.gpg] https://dl.openfoam.com/repos/deb noble main" \
      > /etc/apt/sources.list.d/openfoam.list \
 && apt-get update -q \
 && apt-get install -y -q \
      openfoam2606=$OF_PKG openfoam2606-common=$OF_PKG openfoam2606-tools=$OF_PKG \
      openfoam2606-source=$OF_PKG openfoam2606-tutorials=$OF_PKG \
      python3 bc file less procps time unzip xz-utils \
 && rm -rf /var/lib/apt/lists/* /var/cache/apt/* /var/log/apt /var/log/dpkg.log \
      /usr/share/doc /usr/share/man /usr/share/lintian

FROM foam AS build
ARG JOBS=4
RUN apt-get update -q && apt-get install -y -q openfoam2606-dev=$OF_PKG python3-venv
COPY requirements.txt /tmp/requirements.txt
RUN python3 -m venv /opt/venv \
 && /opt/venv/bin/pip install -q --no-cache-dir --require-hashes -r /tmp/requirements.txt \
 && /opt/venv/bin/pip uninstall -q -y pip
# HiSA goes to /opt/hisa/{bin,lib} instead of a user folder, so every user of the container finds it.
RUN --mount=type=bind,from=hisa_src,target=/hisa_src bash -c ' \
  mkdir -p /build/hisa /opt/hisa/bin /opt/hisa/lib \
  && cp -r /hisa_src/Allwmake /hisa_src/src /hisa_src/applications /hisa_src/versionInfo.H /hisa_src/buildDefs.include /build/hisa/ \
  && source /usr/lib/openfoam/openfoam2606/etc/bashrc; \
  export FOAM_USER_APPBIN=/opt/hisa/bin FOAM_USER_LIBBIN=/opt/hisa/lib WM_NCOMPPROCS=$JOBS LD_LIBRARY_PATH=/opt/hisa/lib:$LD_LIBRARY_PATH; \
  cd /build/hisa && ./Allwmake > /build/hisa.log 2>&1; tail -n 15 /build/hisa.log; \
  test -x /opt/hisa/bin/hisa && test -s /opt/hisa/lib/libhisaModule.so \
  && strip --strip-unneeded /opt/hisa/bin/* /opt/hisa/lib/*.so \
  && echo f6171c155412d43b57260fe52811579e618d3d05 > /opt/hisa/COMMIT \
  && cp /hisa_src/LICENSE /hisa_src/README.md /opt/hisa/ && cp -r /hisa_src/examples /opt/hisa/examples'
# Three external-aerodynamics examples ship meshes of 0.4 to 0.7 GB. Their case files stay, the mesh files go.
RUN cd /opt/hisa/examples \
 && { echo "Mesh files left out of this image to save 1.7 GB (path, bytes). All dictionaries are kept."; \
      find agardB basicFinner modifiedFinner -type f -size +1M -printf '%p %s\n' | sort; } > OMITTED_MESHES.txt \
 && find agardB basicFinner modifiedFinner -type f -size +1M -delete

FROM foam
COPY --from=build /opt/venv /opt/venv
COPY --from=build /opt/hisa /opt/hisa
COPY openfoam-hisa.sh /etc/profile.d/openfoam-hisa.sh
# The stock "ubuntu" account (uid 1000) is replaced by "agent". Everything outside /app and /tmp is closed to it.
RUN userdel -r ubuntu 2>/dev/null; \
    useradd --uid 1000 --no-create-home --home-dir /app --shell /bin/bash agent \
 && mkdir -p /app/input /app/output \
 && chown agent:agent /app /app/output \
 && echo '. /etc/profile.d/openfoam-hisa.sh' >> /etc/bash.bashrc \
 && chmod 755 /var/tmp /run/lock \
 && chmod -R go-w /opt
# OMP_NUM_THREADS is left unset because nproc reports it as the core count.
# Containers share cores through a CPU quota. OpenMPI's default core binding would stack every container on core 0.
ENV BASH_ENV=/etc/profile.d/openfoam-hisa.sh \
    OMPI_MCA_hwloc_base_binding_policy=none \
    OPENBLAS_NUM_THREADS=2 \
    MPLBACKEND=Agg
WORKDIR /app
# No USER line: Harbor uploads files and starts the verifier as the image user, and Inspect writes /tests as that user.
# Run the agent with "docker exec -u agent" or, in Harbor, [agent] user = "agent".
CMD ["sleep", "infinity"]
