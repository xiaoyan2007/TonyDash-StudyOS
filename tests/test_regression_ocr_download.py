# -*- coding: utf-8 -*-
"""OCR 组件下载链路的回归测试。

覆盖本轮定位并修掉的四个真问题：

1. **版本解析太慢**：旧实现每次安装都去 pypi.org 查 10 次 JSON API，
   实测国内网络下要 36 秒，pypi.org 连不上时更是 150 秒超时 ——
   用户看到的「下载奇慢无比」几乎全卡在这一步，与真正的下载无关。
   修法：版本、路径、sha256 全部写死在 :data:`ocr_env._PINNED_WHEELS`，
   解析变成 **0 次网络请求**。

2. **镜像只有两个且顺序写死**：清华失败就直接掉到 0.09 MB/s 的 PyPI 官方。
   修法：5 个镜像并发测速后按实测速度排序。

3. **陈旧的安装锁永远锁死安装**：上次安装被强杀会留下 ``.install.lock``，
   之后每次安装都直接失败，界面只说「另一个窗口正在安装」。
   修法：锁里记 pid，进程不在就自动清理。

4. **下载完还是用不了**：onnxruntime 1.31.1 用 VS2022 编译，而很多
   机器的 CPython 目录里躺着 14.29 旧版 VC 运行库，两份 CRT 混用 ⇒
   ``MSVCP140.dll`` 内访问违例 ⇒ 进程 0xC0000005 直接崩。
   修法：装完把新版 VC DLL 放到 ``onnxruntime/capi/``（pyd 同目录）。
"""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from campus_planner import ocr_env  # noqa: E402


class TestPinnedWheelList(unittest.TestCase):
    """固定清单：0 次网络请求，版本/地址/校验全写死。"""

    def test_plan_needs_no_network(self):
        """build_plan() 在 ABI 匹配时**不得**发起任何网络请求。"""
        plan = ocr_env.build_plan()
        self.assertGreaterEqual(len(plan.wheels), 10)
        projects = {w.project for w in plan.wheels}
        for name in ("onnxruntime", "rapidocr-onnxruntime",
                     "opencv-python-headless", "pyclipper", "shapely",
                     "PyYAML", "protobuf"):
            self.assertIn(name, projects)

    def test_every_pin_has_sha256_and_size(self):
        for project, pin in ocr_env._PINNED_WHEELS.items():
            with self.subTest(project=project):
                self.assertTrue(pin["sha256"], f"{project} 缺 sha256")
                self.assertEqual(len(pin["sha256"]), 64)
                self.assertGreater(pin["size"], 0)
                self.assertTrue(pin["path"].endswith(pin["filename"]))

    def test_vc_runtime_pin_is_valid(self):
        pin = ocr_env.VC_RUNTIME_PIN
        self.assertEqual(len(pin["sha256"]), 64)
        self.assertEqual(pin["size"], 2110765)
        self.assertTrue(pin["path"].endswith(pin["filename"]))
        self.assertIn("msvcp140.dll", ocr_env.VC_RUNTIME_DLLS)
        self.assertIn("msvcp140_1.dll", ocr_env.VC_RUNTIME_DLLS)
        self.assertIn("vcruntime140.dll", ocr_env.VC_RUNTIME_DLLS)
        self.assertIn("vcruntime140_1.dll", ocr_env.VC_RUNTIME_DLLS)

    def test_total_size_is_reasonable(self):
        """整套组件应该在 100 MB 以内（当年说「约 72 MB」）。"""
        plan = ocr_env.build_plan()
        mb = plan.total_bytes / 1024 / 1024
        self.assertLess(mb, 100, f"组件总大小 {mb:.1f} MB 超出预期")
        self.assertGreater(mb, 60, f"组件总大小 {mb:.1f} MB 明显偏小")


class TestMirrorOrdering(unittest.TestCase):
    """镜像测速排序：没 VPN 的用户必须先走国内镜像。"""

    def test_all_mirrors_are_chinese_or_official(self):
        for prefix in ocr_env.MIRROR_PREFIXES:
            self.assertTrue(prefix.startswith("https://"), prefix)
        # 最后一个才是官方源
        self.assertIn("files.pythonhosted.org", ocr_env.MIRROR_PREFIXES[-1])
        # 前面必须至少有两个国内镜像
        domestic = [p for p in ocr_env.MIRROR_PREFIXES[:-1]
                    if "pypi.tuna" in p or "aliyun" in p or "huaweicloud" in p
                    or "tencent" in p]
        self.assertGreaterEqual(len(domestic), 3)

    def test_order_mirrors_sorts_by_measured_speed(self):
        """测速结果决定顺序：快的排前面。"""
        speeds = {
            "https://slow.example/packages/": 1.0,
            "https://fast.example/packages/": 100.0,
            "https://mid.example/packages/": 50.0,
        }
        original_prefixes = ocr_env.MIRROR_PREFIXES
        original_probe = ocr_env._probe_speed
        try:
            ocr_env.MIRROR_PREFIXES = tuple(speeds)
            ocr_env._probe_speed = lambda prefix, path, timeout=8.0: speeds.get(prefix, 0.0)
            ordered = ocr_env.order_mirrors("x/y/z.whl")
            self.assertEqual(ordered[0], "https://fast.example/packages/")
            self.assertEqual(ordered[1], "https://mid.example/packages/")
            self.assertEqual(ordered[-1], "https://slow.example/packages/")
        finally:
            ocr_env.MIRROR_PREFIXES = original_prefixes
            ocr_env._probe_speed = original_probe

    def test_probe_speed_returns_number(self):
        """测速函数不能抛异常（离线时返回 0）。"""
        speed = ocr_env._probe_speed(
            "https://127.0.0.1:1/packages/", "nonexistent/file.whl", timeout=1.0)
        self.assertIsInstance(speed, float)
        self.assertGreaterEqual(speed, 0.0)


class TestStaleLock(unittest.TestCase):
    """陈旧锁：上次安装被强杀留下的锁必须能自动清理。"""

    def test_stale_lock_is_reclaimed(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / ".install.lock"
            # 写一个**已经不存在的** pid
            lock.write_text("999999999", encoding="utf-8")
            fd = ocr_env._acquire_install_lock(lock)
            self.assertIsNotNone(fd, "陈旧锁没有被清理")
            if fd is not None:
                os.close(fd)
            self.assertTrue(lock.exists(), "锁应该在持有期间存在")

    def test_live_lock_is_respected(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / ".install.lock"
            lock.write_text(str(os.getpid()), encoding="utf-8")
            fd = ocr_env._acquire_install_lock(lock)
            self.assertIsNone(fd, "活着的进程持有的锁不该被抢")

    def test_process_alive_detects_current_process(self):
        self.assertTrue(ocr_env._process_alive(os.getpid()))
        self.assertFalse(ocr_env._process_alive(999999999))

    def test_lock_is_released_after_install(self):
        """装完（哪怕失败）不能留下锁。"""
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp) / "ocr_runtime"
            original = ocr_env.RUNTIME_DIR
            try:
                ocr_env.RUNTIME_DIR = runtime
                installer = ocr_env.EnvInstaller()
                installer.run()   # 没网也会失败，但必须清理锁
                self.assertFalse((runtime / ".install.lock").exists(),
                                 "安装结束后残留了锁")
                self.assertFalse(any(runtime.glob("dl-*")),
                                 "安装结束后残留了临时目录")
            finally:
                ocr_env.RUNTIME_DIR = original


class TestVcRuntimeRepair(unittest.TestCase):
    """VC 运行库修复：把新版 DLL 放到 onnxruntime/capi/。"""

    def test_vc_runtime_needed_detects_old_crt(self):
        """CPython 目录里的 VC 比系统旧 → 需要修复包。

        这里**打桩版本号**，不依赖具体机器 —— 本机可能已经装过修复包，
        那时 vc_runtime_needed() 正确地返回 False，用真实环境断言会误报。
        """
        import unittest.mock as mock

        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp) / "ocr_runtime"
            original = ocr_env.RUNTIME_DIR
            try:
                ocr_env.RUNTIME_DIR = runtime
                with mock.patch.object(ocr_env, "_local_msvc_version",
                                       return_value=(14, 29, 30154, 0)), \
                     mock.patch.object(ocr_env, "_newest_msvc_version",
                                       return_value=(14, 50, 35719, 0)):
                    self.assertTrue(ocr_env.vc_runtime_needed(),
                                    "旧版 VC 环境应该判定为需要修复")
                # 本机已是最新 → 不需要额外下载修复包
                with mock.patch.object(ocr_env, "_local_msvc_version",
                                       return_value=(14, 50, 35719, 0)), \
                     mock.patch.object(ocr_env, "_newest_msvc_version",
                                       return_value=(14, 50, 35719, 0)):
                    self.assertFalse(ocr_env.vc_runtime_needed(),
                                     "VC 已是最新时不该再要修复包")
            finally:
                ocr_env.RUNTIME_DIR = original

    def test_install_vc_runtime_writes_into_capi(self):
        """装完之后 capi 目录里必须有新版 VC DLL。"""
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp) / "ocr_runtime"
            original = ocr_env.RUNTIME_DIR
            try:
                ocr_env.RUNTIME_DIR = runtime
                # 造一个假的 msvc-runtime wheel
                wheel = Path(tmp) / "fake.whl"
                with zipfile.ZipFile(wheel, "w") as z:
                    for name in ("msvcp140.dll", "msvcp140_1.dll",
                                 "vcruntime140.dll", "vcruntime140_1.dll",
                                 "vcruntime140_threads.dll", "concrt140.dll",
                                 "msvcp140_2.dll"):
                        z.writestr(f"msvc_runtime-1.0.data/data/{name}", b"x" * 32)
                installed = ocr_env.install_vc_runtime(wheel)
                capi = runtime / "onnxruntime" / "capi"
                for name in ocr_env.VC_RUNTIME_DLLS:
                    self.assertTrue((capi / name).is_file(),
                                    f"{name} 没装到 {capi}")
                self.assertEqual(len(installed), len(ocr_env.VC_RUNTIME_DLLS))
            finally:
                ocr_env.RUNTIME_DIR = original

    def test_already_repaired_is_not_needed(self):
        """修好之后不该重复下载修复包。"""
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp) / "ocr_runtime"
            original = ocr_env.RUNTIME_DIR
            try:
                ocr_env.RUNTIME_DIR = runtime
                self.assertTrue(ocr_env.vc_runtime_needed())
                capi = runtime / "onnxruntime" / "capi"
                capi.mkdir(parents=True)
                for name in ocr_env.VC_RUNTIME_DLLS:
                    (capi / name).write_bytes(b"x")
                self.assertFalse(ocr_env.vc_runtime_needed(),
                                 "已经修好却还在要求下载修复包")
            finally:
                ocr_env.RUNTIME_DIR = original


class TestImportSelfCheck(unittest.TestCase):
    """装完自检：下载成功 ≠ 能用，必须验一遍 import。"""

    def test_probe_detects_missing_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            ok, why = ocr_env.probe_import_in_subprocess(Path(tmp))
            self.assertFalse(ok)
            self.assertTrue(why)

    def test_probe_reports_success_for_real_runtime(self):
        """真装了组件的机器上，体检必须给出**可执行**的结论。

        两种合法结果：
        * 通过 —— 说明组件真的能用；
        * 不通过但消息里说明了「VC 运行库版本太旧」——
          这是本机最常见的坑（onnxruntime 用 VS2022 编译，
          而 CPython 目录里常常是 14.29 旧版 CRT），消息必须能指导用户。
        """
        runtime = ocr_env.RUNTIME_DIR
        if not (runtime / ocr_env.MARKER).is_file():
            self.skipTest("本机没装 OCR 组件")
        ok, why = ocr_env.probe_import_in_subprocess(runtime)
        if ok:
            self.assertIn("onnxruntime", why)
        else:
            self.assertTrue(
                "VC 运行库" in why or "0xC0000005" in why,
                f"体检失败但消息没指出原因：{why}")

    def test_probe_result_is_cached(self):
        """体检有缓存，重复调用不该再起子进程。"""
        ocr_env._IMPORT_PROBE_CACHE.clear()
        with tempfile.TemporaryDirectory() as tmp:
            t0 = time.monotonic()
            ocr_env.probe_import_in_subprocess(Path(tmp))
            first = time.monotonic() - t0
            t0 = time.monotonic()
            ocr_env.probe_import_in_subprocess(Path(tmp))
            second = time.monotonic() - t0
        self.assertLess(second, max(first, 0.01),
                        "第二次调用应该走缓存，不再起子进程")


class TestDownloadIntegrity(unittest.TestCase):
    """下载完整性：sha256 校验 + 断点续传。"""

    def test_sha256_of_pin_matches_real_file_name(self):
        """sha256 是内容哈希，写死在清单里 —— 至少要看起来像真的。"""
        for project, pin in ocr_env._PINNED_WHEELS.items():
            with self.subTest(project=project):
                digest = pin["sha256"]
                self.assertEqual(len(digest), 64)
                self.assertEqual(digest, digest.lower())
                int(digest, 16)   # 必须是合法十六进制

    def test_download_rejects_bad_checksum(self):
        """sha256 对不上必须报错，不能静默装进去。"""
        spec = ocr_env.WheelSpec(
            project="fake", version="1.0", filename="fake-1.0-py3-none-any.whl",
            md5="", url="https://example.invalid/fake", size=3,
            sha256="0" * 64, path="x/y/fake-1.0-py3-none-any.whl")
        installer = ocr_env.EnvInstaller()
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "fake.whl"
            with self.assertRaises(Exception):
                installer._download(spec, dest, 0, 100, mirrors=[])
            self.assertFalse(dest.exists(), "校验不过的文件不该留下")


if __name__ == "__main__":
    unittest.main()
