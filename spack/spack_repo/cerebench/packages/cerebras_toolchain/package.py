from spack_repo.builtin.build_systems.generic import Package

from spack.package import *


class CerebrasToolchain(Package):
    """The Cerebras host toolchain cerebench drives: paint, milink, weight,
    miset, miget, mielf, elfmi, simfabric and csclient.

    TODO, get Tungsten/Paint SDK live:

        packages:
          cerebras-toolchain:
            buildable: false
            externals:
            - spec: cerebras-toolchain@=site
              prefix: /projects/cerebras/sysroot-zen4
    """

    homepage = "https://www.cerebras.ai"
    has_code = False

    version("site")

    def install(self, spec, prefix):
        raise InstallError(
            "cerebras-toolchain can't be built by Spack: declare the site's "
            "toolchain as an external (see spack/README.md in cerebench)"
        )
