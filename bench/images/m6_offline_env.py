"""Harbor environment for this project's VM: Docker with `network_mode: none`, no egress sidecar.

M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4

Stock Harbor 0.31.0 enforces "no-network" with a sidecar container built from the third-party image gogost/gost and
first starts an alpine container as a kernel probe. Both are outside the image sources allowed for this project. This
class runs an unmodified task with the compose overlay that Harbor itself ships for "no network": the container has a
loopback interface and nothing else. It refuses allowlists and any change of policy between phases, so it cannot run an
agent that calls a model API from inside the container. It is meant for the oracle and nop agents.

Use:  PYTHONPATH=bench/images harbor run -p <task> -a oracle -e m6_offline_env:OfflineDockerEnvironment
"""

from typing import override

from harbor.environments.capabilities import EnvironmentCapabilities
from harbor.environments.docker import COMPOSE_NO_NETWORK_PATH
from harbor.environments.docker.docker import DockerEnvironment


class OfflineDockerEnvironment(DockerEnvironment):
    @staticmethod
    @override
    def _requires_egress_control(*, startup_network_policy, phase_network_policies) -> bool:
        return False

    @property
    @override
    def capabilities(self) -> EnvironmentCapabilities:
        return super().capabilities.model_copy(update={"disable_internet": True})

    @property
    @override
    def _docker_compose_paths(self):
        paths = super()._docker_compose_paths
        return [*paths, COMPOSE_NO_NETWORK_PATH] if self._network_disabled else paths
