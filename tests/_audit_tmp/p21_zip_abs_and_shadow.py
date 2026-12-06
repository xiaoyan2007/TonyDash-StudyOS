"""Probe: (1) zip 成员为绝对路径/盘符时 extractall 的落点；
        (2) 解压目录被 insert(0) 进 sys.path 后是否遮蔽应用自带的同名包。"""
import sys, tempfile, zipfile, os
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path.cwd()))

tmp = Path(tempfile.mkdtemp(prefix="zabs_"))
target = tmp / "ocr_runtime"; target.mkdir()
zp = tmp / "m.zip"
with zipfile.ZipFile(zp, "w") as z:
    z.writestr("/abs_evil.txt", "x")
    z.writestr("C:/drive_evil.txt", "y")
    z.writestr("normal.txt", "z")
with zipfile.ZipFile(zp) as z:
    print("members:", z.namelist())
    z.extractall(target)
out = sorted(p.relative_to(target).as_posix() for p in target.rglob("*"))
print("解压后 runtime 树:", out)
outside = [p for p in tmp.rglob("*") if p.parent == tmp and p.name.endswith("_evil.txt")]
print("逃出 runtime 的文件:", [str(p) for p in outside])

# sys.path 遮蔽
from campus_planner import ocr_env
print("runtime 里被解压的顶层包名(示例): packaging/yaml/six/cv2/onnxruntime")
