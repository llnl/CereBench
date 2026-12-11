from spack_repo.builtin.build_systems.python import PythonPackage

from spack.package import *


class Cerebench(PythonPackage):
    """Benchmark suite for the Cerebras wafer-scale engine, written in
    Tungsten/Paint. use simulator (simfabric) or on the wafer (csclient)."""

    homepage = "https://github.com/llnl/cerebench"
    git = "https://github.com/llnl/cerebench.git"

    license("MIT")

    version("main", branch="main")

    variant("plots", default=False, description="matplotlib, for the plotting tools")

    depends_on("python@3.11:", type=("build", "run"))
    depends_on("py-setuptools@61:", type="build")
    depends_on("py-numpy", type="run")
    depends_on("py-matplotlib", type="run", when="+plots")
    # the benchmarks are Makefiles; the Cerebras t:wools themselves only come from the site (see cerebras-toolchain)
    depends_on("gmake", type="run")
    depends_on("cerebras-toolchain", type="run")

    @run_after("install")
    def install_suite(self):
        # benchmark sources, descriptions and site profiles aren't python,
        # so they go next to the package and CEREBENCH_ROOT points there
        share = join_path(self.prefix.share, "cerebench")
        with working_dir(self.stage.source_path):
            for name in ("src", "benchmarks", "sites", "tools"):
                install_tree(name, join_path(share, name))

    def setup_run_environment(self, env):
        env.set("CEREBENCH_ROOT", join_path(self.prefix.share, "cerebench"))
