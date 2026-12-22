# Test compilation of source code FMUs from various vendors
from tempfile import TemporaryDirectory

import pytest
from fmpy import simulate_fmu, extract
from fmpy.build import build_platform_binary
from fmpy.util import download_file, create_zip_archive
import os
from fmpy.util import create_cmake_project


urls = [
    'https://github.com/modelica/fmi-cross-check/raw/refs/heads/master/fmus/2.0/cs/c-code/MapleSim/2021.2/Rectifier/Rectifier.fmu',
    'https://github.com/CATIA-Systems/dymola-fmi-compatibility/raw/refs/heads/main/2025x,%202024-10-11/CoupledClutches_fmi2_Cvode.fmu',
    # 'https://github.com/CATIA-Systems/dymola-fmi-compatibility/raw/refs/heads/main/2025x,%202024-10-11/CoupledClutches_fmi3_Cvode.fmu',
]


@pytest.mark.parametrize('url', urls)
def test_cmake(url):
    """ Create a CMake project """

    from subprocess import check_call
    import shutil
    from fmpy.util import visual_c_versions

    try:
        # check if CMake is installed
        check_call(['cmake'])
        cmake_available = True
    except:
        cmake_available = False

    filename = download_file(url)

    model_name, _ = os.path.splitext(filename)

    # clean up
    if os.path.isdir(model_name):
        shutil.rmtree(model_name)

    # create the CMake project
    create_cmake_project(filename, model_name)

    if not cmake_available:
        return  # skip compilation

    # generate the build system
    cmake_args = ['cmake', '.']

    vc_versions = visual_c_versions()

    if os.name == 'nt':
        if 170 in vc_versions:
            cmake_args += ['-G', 'Visual Studio 17 2022', '-A', 'x64']
        elif 160 in vc_versions:
            cmake_args += ['-G', 'Visual Studio 16 2019', '-A', 'x64']
        elif 150 in vc_versions:
            cmake_args += ['-G', 'Visual Studio 15 2017 Win64']
        elif 140 in vc_versions:
            cmake_args += ['-G', 'Visual Studio 14 2015 Win64']
        elif 120 in vc_versions:
            cmake_args += ['-G', 'Visual Studio 12 2013 Win64']
        elif 110 in vc_versions:
            cmake_args += ['-G', 'Visual Studio 11 2012 Win64']

    check_call(args=cmake_args, cwd=model_name)

    # run the build system
    check_call(args=['cmake', '--build', '.'], cwd=model_name)

    # simulate the FMU
    result = simulate_fmu(filename=os.path.join(model_name, filename))

    assert result is not None


def test_build_fmi3_include_directories(tmp_path):
    from pathlib import Path
    import fmpy
    from fmpy.build import create_cmake_settings

    unzipdir = tmp_path / "fmu"
    sources_dir = unzipdir / "sources"
    inc_dir = sources_dir / "custom_inc"
    inc_dir.mkdir(parents=True)

    (unzipdir / "modelDescription.xml").write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<fmiModelDescription fmiVersion="3.0" modelName="TestInclude" instantiationToken="{TestInclude}">
  <ModelExchange modelIdentifier="TestInclude"/>
  <ModelVariables>
    <Float64 name="time" valueReference="0" causality="independent" variability="continuous"/>
    <Float64 name="y" valueReference="1" causality="output"/>
  </ModelVariables>
  <ModelStructure>
    <Output valueReference="1"/>
  </ModelStructure>
</fmiModelDescription>
""",
        encoding="utf-8",
    )
    (sources_dir / "buildDescription.xml").write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<fmiBuildDescription fmiVersion="3.0">
  <BuildConfiguration modelIdentifier="TestInclude">
    <SourceFileSet>
      <SourceFile name="model.c"/>
      <IncludeDirectory name="custom_inc"/>
    </SourceFileSet>
  </BuildConfiguration>
</fmiBuildDescription>
""",
        encoding="utf-8",
    )
    (inc_dir / "helper.h").write_text("#define HELPER_VALUE 42\n", encoding="utf-8")
    (sources_dir / "model.c").write_text(
        '#include "helper.h"\nint helper_value(void) { return HELPER_VALUE; }\n',
        encoding="utf-8",
    )

    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    create_cmake_settings(unzipdir=unzipdir, build_dir=cache_dir)
    cache_text = (cache_dir / "CMakeCache.txt").read_text(encoding="utf-8")
    assert f"FMI_INCLUDE_DIRS:STRING={sources_dir.as_posix()};{inc_dir.as_posix()}" in cache_text

    fmu_zip = tmp_path / "TestInclude.fmu"
    create_zip_archive(fmu_zip, unzipdir)
    project_dir = tmp_path / "cmake_project"
    project_dir.mkdir()
    create_cmake_project(fmu_zip, project_dir)
    cmake_text = (project_dir / "CMakeLists.txt").read_text(encoding="utf-8")
    assert '"${CMAKE_CURRENT_SOURCE_DIR}/sources/custom_inc"' in cmake_text

    build_dir = tmp_path / "build"
    build_dir.mkdir()
    build_platform_binary(unzipdir=unzipdir, build_dir=build_dir)
    expected_bin = unzipdir / "binaries" / fmpy.platform_tuple / ("TestInclude" + fmpy.sharedLibraryExtension)
    assert Path(expected_bin).is_file()

