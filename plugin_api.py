"""Explicitly loaded trusted local Python plugins. Not a security sandbox."""
import importlib.util, uuid
from pathlib import Path
from v3_engine import publish

def load(path):
    p=Path(path).resolve(strict=True)
    if p.suffix.lower()!='.py': raise ValueError('Select a Python plugin.')
    spec=importlib.util.spec_from_file_location('uc_plugin_'+uuid.uuid4().hex,p); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    if getattr(module,'API_VERSION',None)!=1 or not callable(getattr(module,'convert',None)): raise ValueError('Plugin must expose API_VERSION=1 and convert(source, output, stop).')
    return module

def convert(module,source,target,stop):
    return publish([source],target,stop,lambda srcs,dst:module.convert(srcs[0],dst,stop))
