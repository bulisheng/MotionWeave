"""Build the GUI and CLI/MCP executable from one shared, allowlisted Windows runtime."""
import argparse
import os
import subprocess
import sys
from pathlib import Path
from package_windows import icon

BASE=Path(__file__).resolve().parents[1]
EXCLUDES=["scipy","skimage","torch","matplotlib","IPython","pandas","tkinter","pytest","playwright","PyQt5",
          "PyQt6","PySide6","cv2","notebook","tensorflow","transformers","numba","sphinx","setuptools.tests"]


def build(folder):
    folder.mkdir(parents=True,exist_ok=False)
    img=folder/"app.ico"
    icon(img)
    files=[]
    for d in ('web','workbench','assets/kenney','adapters','engine2','directions'):
        files.append((str(BASE/d),d))
    for name in ("Puffstar","Nova","Vision","Milo"):
        files.append((str(BASE/"examples"/(name+".mw.json")),"examples"))
    files.append((str(BASE/"examples"/"Puffstar.zip"),"examples"))
    for name in ('map-plan.json','board-plan.json','focus-copy.json','focus-art.json'):
        files.append((str(BASE/"deliverables"/name),"deliverables"))
    for src,dst in files:
        if not Path(src).resolve().is_relative_to(BASE) or not Path(src).exists():
            raise ValueError(src)
    spec=f"""# -*- mode: python ; coding: utf-8 -*-
a = Analysis([{str(BASE/'mw.py')!r}],pathex=[{str(BASE)!r}],binaries=[],datas={files!r},hiddenimports=[],
             hookspath=[],hooksconfig={{}},runtime_hooks=[],excludes={EXCLUDES!r},noarchive=False)
pyz = PYZ(a.pure)
gui = EXE(pyz,a.scripts,[],exclude_binaries=True,name='MotionWeave',debug=False,strip=False,upx=False,
          console=False,icon={str(img)!r})
cli = EXE(pyz,a.scripts,[],exclude_binaries=True,name='mw',debug=False,strip=False,upx=False,
          console=True,icon={str(img)!r})
dist = COLLECT(gui,cli,a.binaries,a.datas,strip=False,upx=False,name='Windows')
"""
    source=folder/"Toolbox.spec"
    source.write_text(spec,encoding="utf8")
    env=dict(os.environ,PYINSTALLER_CONFIG_DIR=str(folder/"cache"),PYTHONDONTWRITEBYTECODE="1")
    subprocess.run([sys.executable,"-B","-m","PyInstaller","--distpath",str(folder/"dist"),
                    "--workpath",str(folder/"build"),"--log-level","WARN",str(source)],check=True,env=env)
    root=folder/"dist/Windows"
    for name in ('MotionWeave.exe','mw.exe'):
        assert (root/name).is_file()
    print("Build ready",root)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    build(parser.parse_args().out.resolve())
