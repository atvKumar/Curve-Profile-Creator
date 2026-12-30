"""Build a release package with Blender's official extension CLI (Python 3.11+)."""
import argparse
import ast
import hashlib
from pathlib import Path
import subprocess
import sys
import tomllib
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def run(*args):
    print("+",*args,flush=True)
    subprocess.run([str(x) for x in args],cwd=ROOT,check=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--blender",default="blender",help="Blender executable path")
    args=p.parse_args()
    manifest=tomllib.loads((ROOT/"blender_manifest.toml").read_text(encoding="utf-8"))
    version=manifest["version"]
    assert manifest["blender_version_min"]=="5.2.0"
    tree=ast.parse((ROOT/"__init__.py").read_text(encoding="utf-8"))
    versions=[ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign)
              and any(isinstance(t,ast.Name) and t.id=="EXTENSION_VERSION" for t in n.targets)]
    assert versions==[version], "Manifest and runtime version differ"
    for file in ROOT.glob("*.py"):
        compile(file.read_bytes(),str(file),"exec")
    run(sys.executable,ROOT/"tests/test_profile_sampling.py")
    run(sys.executable,ROOT/"tests/g5_sweep_paths.py")
    dist=ROOT/"dist"
    dist.mkdir(exist_ok=True)
    target=dist/f"{manifest['id']}-{version}.zip"
    run(args.blender,"--command","extension","validate",ROOT)
    run(args.blender,"--command","extension","build","--source-dir",ROOT,"--output-filepath",target)
    with zipfile.ZipFile(target) as z:
        names=set(z.namelist())
        required={"edge_sets.py","assemblies.py","assembly_editor.py","blender_manifest.toml","__init__.py","profile_optimizer.py","profile_sampling.py","component_assembly.py","size_tools.py","curve_point_tools.py","parametric_point_tools.py","dimension_tools.py","dimension_layout.py","curve_conversion.py","profile_recognition.py","bezier_handle_tools.py","component_handles.py","icons/BEZIER_PROFILE.png"}
        if not required<=names:
            raise RuntimeError("Missing runtime package files: "+str(required-names))
        blocked=tuple(("tests/","tools/","docs/",".git/",".github/","dist/"))
        if any(n.startswith(blocked) or "__pycache__" in n or n.endswith((".pyc",".zip")) for n in names):
            raise RuntimeError("Package contains development artifacts")
        if z.testzip() is not None:
            raise RuntimeError("Corrupt extension archive")
    run(args.blender,"--command","extension","validate",target)
    print("Package:",target)
    print("SHA-256:",hashlib.sha256(target.read_bytes()).hexdigest())


if __name__=="__main__":
    main()
