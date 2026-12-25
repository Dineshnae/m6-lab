# Loads OpenFOAM v2606, HiSA and the Python environment.
# Sourced by login shells (/etc/profile.d), interactive shells (/etc/bash.bashrc) and non-interactive bash (BASH_ENV),
# so "docker exec ... bash -c" and scripts see the same environment as a login shell. Runs once per process tree.
if [ -n "${BASH_VERSION:-}" ]; then
  case ":$PATH:" in
    *":/opt/hisa/bin:"*) ;;
    *)
      . /usr/lib/openfoam/openfoam2606/etc/bashrc
      export PATH="/opt/venv/bin:/opt/hisa/bin:$PATH"
      export LD_LIBRARY_PATH="/opt/hisa/lib:$LD_LIBRARY_PATH"
      ;;
  esac
fi
