"""Assemble a Vercel-ready folder (light backend, no torch) at deploy/vercel/out and print the deploy command.
Usage: python deploy/vercel/build.py   then   cd deploy/vercel/out && npx vercel deploy --prod --token $VERCEL_TOKEN"""
import os, shutil, subprocess
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.dirname(os.path.dirname(here)); out = os.path.join(here, "out")
keep = os.path.join(out, ".vercel")
tmp = None
if os.path.isdir(keep):  # keep the project link between builds
    tmp = os.path.join(here, ".vercel_keep"); shutil.rmtree(tmp, ignore_errors=True); shutil.move(keep, tmp)
shutil.rmtree(out, ignore_errors=True); os.makedirs(os.path.join(out, "api"))
shutil.copytree(os.path.join(root, "backend"), os.path.join(out, "backend"), ignore=shutil.ignore_patterns("__pycache__", "*.pt", "*.pyc"))
shutil.copy(os.path.join(here, "api_index.py"), os.path.join(out, "api", "index.py"))
for f in ("requirements.txt", "vercel.json"):
    shutil.copy(os.path.join(here, f), os.path.join(out, f))
md = os.path.join(out, "models"); os.makedirs(md)
for f in ("yolov8n.onnx", "waste_cls.onnx", "waste_det.onnx"):
    if not os.path.exists(os.path.join(root, "models", f)):
        continue  # light ONNX copies of the detector / classifier (export: see README "Online demo")
    shutil.copy(os.path.join(root, "models", f), os.path.join(md, f))
fe = os.path.join(root, "frontend")
subprocess.check_call("npm run build", cwd=fe, shell=True)
shutil.copytree(os.path.join(fe, "dist"), os.path.join(out, "public"))
shutil.copy(os.path.join(root, "backend", "default_login.png"), os.path.join(out, "backend", "default_login.png"))
if tmp:
    shutil.move(tmp, keep)
print("ready:", out)
