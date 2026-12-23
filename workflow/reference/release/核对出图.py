# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Exercised on a neutral public fixture by examples/production_release.py and tests/test_production_release.py;
# private artwork, prompt text and model weights are not shipped.
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""只读核对整套打样包和工程贴图，不执行出图或覆盖文件。"""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import zipfile

ROOT = Path(os.environ.get("HELMET_WORKSPACE", Path(__file__).resolve().parents[3]))
project = ROOT / "artwork_data" / "custom_art" / "shell_atlas"

def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as file:
        for part in iter(lambda: file.read(1048576), b""):
            value.update(part)
    return value.hexdigest()

def check(folder):
    output = folder / "平面出图"
    specs = json.loads((folder / "tools" / "atlas_specs.json").read_text("utf-8-sig"))
    package = output / "厂家打样_当前贴图.zip"
    index = "尺寸与变形.csv"
    result = []
    with zipfile.ZipFile(package) as z:
        table = z.read(index)
        if table != (output / index).read_bytes():
            result.append("整套打样包的尺寸表与出图目录不同。")
        rows = list(csv.DictReader(io.StringIO(table.decode("utf-8-sig"))))
        known = {row["编号"]:row["SHA256"] for row in rows}
        if set(known) != set(specs["pieces"]) or len(rows) != len(known):
            result.append("打样包中的片号与工作模板不一致。")
        missing, changed = [], []
        for code in specs["pieces"]:
            image = folder / "贴图" / (code + ".png")
            if not image.is_file():
                missing.append(code)
            elif digest(image) != known.get(code):
                changed.append(code)
        if missing:
            result.append("工程缺少贴图  " + "、".join(missing))
        if changed:
            result.append("与上次整套出图不同的贴图  " + "、".join(changed))
        for group, data in specs["boards"].items():
            names = ("试贴纸样.pdf", "印刷出血2mm.pdf", "刀线.svg", "刀线.dxf")
            for suffix in names:
                name = group + "_" + data["title"] + "_" + suffix
                if digest(output / name) != hashlib.sha256(z.read(name)).hexdigest():
                    result.append(name + " 与打样包中的文件不同。")
    return result

def main():
    try:
        errors = check(project)
    except (OSError, ValueError, KeyError, csv.Error, zipfile.BadZipFile) as exc:
        errors = ["整套打样包未生成、正在写入或文件不完整。", str(exc)]
    if "--check" in sys.argv:
        print("\n".join(errors) if errors else "整套打样包记录的贴图与工程一致，纸样、印刷稿和刀线与目录一致。")
        return 1 if errors else 0
    if not errors:
        os.startfile(project / "平面出图")
        return 0
    import tkinter as tk
    from tkinter import messagebox
    window = tk.Tk()
    window.withdraw()
    notice = "\n".join(errors[:4])
    notice += "\n\n如需更新整套文件，在换图工具里点「保存并生成全部文件」。本次核对不修改文件，也不检查「仅所选」目录。\n\n打开已有出图目录吗？"
    if messagebox.askyesno("整套出图需要核对", notice, icon="warning", parent=window):
        os.startfile(project / "平面出图" if (project / "平面出图").exists() else project)
    window.destroy()
    return 0
if __name__ == "__main__":
    sys.exit(main())
