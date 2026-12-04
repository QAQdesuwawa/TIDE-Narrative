"""Explicit local GPU configuration and log evidence; never silently use CPU."""
import re
import os
import shutil
import subprocess
from pathlib import Path


DEFAULT_RUNTIME=Path(os.environ.get('NARRATIVE_LLAMA_SERVER') or shutil.which('llama-server') or 'llama-server')


def gpu_arguments(executable=DEFAULT_RUNTIME, device='Vulkan0'):
    result=subprocess.run([str(executable),'--list-devices'],capture_output=True,text=True,
                          timeout=20,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode:
        raise RuntimeError('GPU inventory failed')
    inventory=result.stdout+result.stderr
    if not any(line.strip().startswith(device+':') and 'NVIDIA' in line for line in inventory.splitlines()):
        raise RuntimeError('requested NVIDIA GPU unavailable; no CPU fallback')
    return ['--device',device,'-ngl','99','-lv','5'],inventory


def verify_offload(log):
    matches=re.findall(r'offloaded\s+(\d+)/(\d+)\s+layers',log)
    if not matches or not any(int(a)>0 and a==b for a,b in matches):
        raise RuntimeError('full GPU layer offload not confirmed')
    if 'NVIDIA' not in log:
        raise RuntimeError('NVIDIA device not confirmed in server log')
    return {'full_offload':True,'layers':matches[-1],
            'evidence':[line for line in log.splitlines() if 'offloaded' in line or ('NVIDIA' in line and 'Vulkan' in line)]}
