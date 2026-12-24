#!/usr/bin/env python3
"""
Build Apple XCFrameworks (macOS arm64+x86_64, iOS arm64, iOS Simulator arm64+x86_64)
for Omniphony (Orender.xcframework) and harletty-bridge (Dolby/DTS/IAMF).
"""

import hashlib
import os
import plistlib
import shutil
import subprocess
import tarfile
import urllib.request
from pathlib import Path

TARGETS = [
    {
        "name": "macos-arm64",
        "rust_target": "aarch64-apple-darwin",
        "sdk": "macosx",
        "arch": "arm64",
        "cmake_sys": "Darwin",
        "deploy_env": "MACOSX_DEPLOYMENT_TARGET",
        "deploy_ver": "12.0",
        "cmake_deploy_flag": "-DCMAKE_OSX_DEPLOYMENT_TARGET=12.0",
        "min_flag": "-mmacosx-version-min=12.0",
    },
    {
        "name": "macos-x86_64",
        "rust_target": "x86_64-apple-darwin",
        "sdk": "macosx",
        "arch": "x86_64",
        "cmake_sys": "Darwin",
        "deploy_env": "MACOSX_DEPLOYMENT_TARGET",
        "deploy_ver": "12.0",
        "cmake_deploy_flag": "-DCMAKE_OSX_DEPLOYMENT_TARGET=12.0",
        "min_flag": "-mmacosx-version-min=12.0",
    },
    {
        "name": "ios-arm64",
        "rust_target": "aarch64-apple-ios",
        "sdk": "iphoneos",
        "arch": "arm64",
        "cmake_sys": "iOS",
        "deploy_env": "IPHONEOS_DEPLOYMENT_TARGET",
        "deploy_ver": "15.0",
        "cmake_deploy_flag": "-DCMAKE_OSX_DEPLOYMENT_TARGET=15.0",
        "min_flag": "-miphoneos-version-min=15.0",
    },
    {
        "name": "ios-sim-arm64",
        "rust_target": "aarch64-apple-ios-sim",
        "sdk": "iphonesimulator",
        "arch": "arm64",
        "cmake_sys": "iOS",
        "deploy_env": "IPHONEOS_DEPLOYMENT_TARGET",
        "deploy_ver": "15.0",
        "cmake_deploy_flag": "-DCMAKE_OSX_DEPLOYMENT_TARGET=15.0",
        "min_flag": "-mios-simulator-version-min=15.0",
    },
    {
        "name": "ios-sim-x86_64",
        "rust_target": "x86_64-apple-ios",
        "sdk": "iphonesimulator",
        "arch": "x86_64",
        "cmake_sys": "iOS",
        "deploy_env": "IPHONEOS_DEPLOYMENT_TARGET",
        "deploy_ver": "15.0",
        "cmake_deploy_flag": "-DCMAKE_OSX_DEPLOYMENT_TARGET=15.0",
        "min_flag": "-mios-simulator-version-min=15.0",
    },
]

LIBS = [
    ("Orender", "liborender.dylib", "com.omghub.spatial.Orender", "omniphony"),
    ("HarlettyDolbyBridge", "libharletty_dolby_bridge.dylib", "com.omghub.spatial.HarlettyDolbyBridge", "harletty"),
    ("HarlettyDtsBridge", "libharletty_dts_bridge.dylib", "com.omghub.spatial.HarlettyDtsBridge", "harletty"),
    ("HarlettyIamfBridge", "libharletty_iamf_bridge.dylib", "com.omghub.spatial.HarlettyIamfBridge", "harletty"),
]


def run(cmd, env=None, cwd=None):
    print(f"+ {' '.join(map(str, cmd))}", flush=True)
    subprocess.run(cmd, check=True, env=env, cwd=cwd)


def sdk_path(sdk: str) -> str:
    return subprocess.check_output(["xcrun", "--sdk", sdk, "--show-sdk-path"], text=True).strip()


def build_opus_for_target(opus_src: Path, work: Path, t: dict) -> Path:
    prefix = work / "opus" / t["name"]
    lib_a = prefix / "lib" / "libopus.a"
    if lib_a.exists():
        return prefix / "lib"
    bdir = work / "opus-build" / t["name"]
    if bdir.exists():
        shutil.rmtree(bdir)
    sysroot = sdk_path(t["sdk"])
    cc = subprocess.check_output(["xcrun", "--sdk", t["sdk"], "--find", "clang"], text=True).strip()
    run([
        "cmake",
        "-S", str(opus_src),
        "-B", str(bdir),
        "-DCMAKE_BUILD_TYPE=Release",
        f"-DCMAKE_SYSTEM_NAME={t['cmake_sys']}",
        f"-DCMAKE_OSX_SYSROOT={sysroot}",
        f"-DCMAKE_OSX_ARCHITECTURES={t['arch']}",
        t["cmake_deploy_flag"],
        f"-DCMAKE_C_COMPILER={cc}",
        f"-DCMAKE_INSTALL_PREFIX={prefix}",
        "-DCMAKE_POSITION_INDEPENDENT_CODE=ON",
        "-DBUILD_SHARED_LIBS=OFF",
        "-DOPUS_BUILD_SHARED_LIBRARY=OFF",
        "-DOPUS_BUILD_TESTING=OFF",
        "-DOPUS_BUILD_PROGRAMS=OFF",
        "-DOPUS_INSTALL_PKG_CONFIG_MODULE=OFF",
        "-DOPUS_INSTALL_CMAKE_CONFIG_MODULE=OFF",
    ])
    run(["cmake", "--build", str(bdir), "--parallel", "--target", "install"])
    assert lib_a.exists(), f"Missing {lib_a}"
    return prefix / "lib"


def make_framework(fw_dir: Path, name: str, bundle_id: str, dylib_path: Path, platform_name: str, min_os: str):
    if fw_dir.exists():
        shutil.rmtree(fw_dir)

    plist = {
        "CFBundleDevelopmentRegion": "en",
        "CFBundleExecutable": name,
        "CFBundleIdentifier": bundle_id,
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": name,
        "CFBundlePackageType": "FMWK",
        "CFBundleShortVersionString": "1.0.0",
        "CFBundleVersion": "1",
        "CFBundleSupportedPlatforms": [platform_name],
    }

    if platform_name == "MacOSX":
        # macOS requires a standard versioned (non-shallow) framework bundle layout.
        plist["LSMinimumSystemVersion"] = min_os
        ver_a = fw_dir / "Versions" / "A"
        res_dir = ver_a / "Resources"
        res_dir.mkdir(parents=True, exist_ok=True)

        bin_path = ver_a / name
        shutil.copy2(dylib_path, bin_path)
        run(["install_name_tool", "-id", f"@rpath/{name}.framework/Versions/A/{name}", str(bin_path)])

        with (res_dir / "Info.plist").open("wb") as f:
            plistlib.dump(plist, f)

        os.symlink("A", fw_dir / "Versions" / "Current")
        os.symlink(f"Versions/Current/{name}", fw_dir / name)
        os.symlink("Versions/Current/Resources", fw_dir / "Resources")
    else:
        plist["MinimumOSVersion"] = min_os
        fw_dir.mkdir(parents=True, exist_ok=True)
        bin_path = fw_dir / name
        shutil.copy2(dylib_path, bin_path)
        run(["install_name_tool", "-id", f"@rpath/{name}.framework/{name}", str(bin_path)])

        with (fw_dir / "Info.plist").open("wb") as f:
            plistlib.dump(plist, f)

    run(["codesign", "--force", "--sign", "-", str(fw_dir)])


def main():
    root = Path.cwd()
    work = root / "apple_work"
    work.mkdir(parents=True, exist_ok=True)

    opus_ver = os.environ.get("OPUS_VERSION", "1.6.1")
    opus_url = os.environ.get("OPUS_URL", f"https://downloads.xiph.org/releases/opus/opus-{opus_ver}.tar.gz")
    opus_tar = work / f"opus-{opus_ver}.tar.gz"
    if not opus_tar.exists():
        print(f"Downloading {opus_url}...", flush=True)
        urllib.request.urlretrieve(opus_url, opus_tar)
    opus_src = work / f"opus-{opus_ver}"
    if not opus_src.exists():
        with tarfile.open(opus_tar) as tf:
            tf.extractall(work)

    omni_dir = root / "Omniphony" / "omniphony-renderer"
    harletty_dir = root / "harletty-bridge"

    for t in TARGETS:
        print(f"\n=== Building Apple target: {t['name']} ({t['rust_target']}) ===", flush=True)
        opus_lib_dir = build_opus_for_target(opus_src, work, t)
        env = os.environ.copy()
        env[t["deploy_env"]] = t["deploy_ver"]
        env["OPUS_LIB_DIR"] = str(opus_lib_dir)
        env["OPUS_STATIC"] = "1"
        env["SDKROOT"] = sdk_path(t["sdk"])

        run(
            ["cargo", "build", "--release", "--locked", "--target", t["rust_target"], "-p", "orender_ffi"],
            env=env,
            cwd=omni_dir,
        )
        run(
            [
                "cargo", "build", "--release", "--locked", "--target", t["rust_target"],
                "-p", "harletty-dolby-bridge",
                "-p", "harletty-dts-bridge",
                "-p", "harletty-iamf-bridge",
            ],
            env=env,
            cwd=harletty_dir,
        )

    out_stage = work / "xc_stage"
    if out_stage.exists():
        shutil.rmtree(out_stage)
    out_stage.mkdir(parents=True, exist_ok=True)

    final_dir = root / "dist" / "apple-xcframeworks"
    if final_dir.exists():
        shutil.rmtree(final_dir)
    (final_dir / "include").mkdir(parents=True, exist_ok=True)
    shutil.copy2(omni_dir / "orender_ffi" / "include" / "orender.h", final_dir / "include" / "orender.h")

    for fw_name, dylib_name, bundle_id, src_kind in LIBS:
        base_target_dir = (omni_dir if src_kind == "omniphony" else harletty_dir) / "target"
        mac_arm = base_target_dir / "aarch64-apple-darwin" / "release" / dylib_name
        mac_x64 = base_target_dir / "x86_64-apple-darwin" / "release" / dylib_name
        ios_arm = base_target_dir / "aarch64-apple-ios" / "release" / dylib_name
        sim_arm = base_target_dir / "aarch64-apple-ios-sim" / "release" / dylib_name
        sim_x64 = base_target_dir / "x86_64-apple-ios" / "release" / dylib_name

        mac_uni = out_stage / f"{fw_name}-macos.dylib"
        sim_uni = out_stage / f"{fw_name}-iossim.dylib"
        run(["lipo", "-create", str(mac_arm), str(mac_x64), "-output", str(mac_uni)])
        run(["lipo", "-create", str(sim_arm), str(sim_x64), "-output", str(sim_uni)])

        mac_fw = out_stage / "macos" / f"{fw_name}.framework"
        ios_fw = out_stage / "ios" / f"{fw_name}.framework"
        sim_fw = out_stage / "iossim" / f"{fw_name}.framework"

        make_framework(mac_fw, fw_name, bundle_id, mac_uni, "MacOSX", "12.0")
        make_framework(ios_fw, fw_name, bundle_id, ios_arm, "iPhoneOS", "15.0")
        make_framework(sim_fw, fw_name, bundle_id, sim_uni, "iPhoneSimulator", "15.0")

        xc_out = final_dir / f"{fw_name}.xcframework"
        run([
            "xcodebuild", "-create-xcframework",
            "-framework", str(mac_fw),
            "-framework", str(ios_fw),
            "-framework", str(sim_fw),
            "-output", str(xc_out),
        ])

    zip_path = root / "dist" / "omghub-spatial-audio-apple-xcframeworks.zip"
    if zip_path.exists():
        zip_path.unlink()
    run(["zip", "-r", "-y", str(zip_path), "."], cwd=final_dir)
    sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    (root / "dist" / "omghub-spatial-audio-apple-xcframeworks.zip.sha256").write_text(
        f"{sha}  {zip_path.name}\n", encoding="utf-8"
    )
    print(f"Built {zip_path} (sha256={sha})", flush=True)


if __name__ == "__main__":
    main()
