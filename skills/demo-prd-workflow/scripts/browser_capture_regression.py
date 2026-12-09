"""Portable entry for the browser policy regression; no browser installation."""
import argparse,json,shutil,subprocess
from pathlib import Path
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--node',default=shutil.which('node'));a=p.parse_args()
 if not a.node:raise SystemExit('An existing permitted Node runtime is required')
 r=subprocess.run([a.node,str(Path(__file__).with_suffix('.mjs'))],capture_output=True,text=True)
 print(r.stdout,end='');
 if r.returncode:print(r.stderr,end='')
 raise SystemExit(r.returncode)
