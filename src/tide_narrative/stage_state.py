"""Explicit local continuation source, independent of model prompts."""
import json
import sqlite3
from pathlib import Path
from .pipeline import atomic


def resolve_source_index(base, explicit=None):
    base=Path(base).resolve()
    manifest=base/'current-third-state.json'
    if explicit is not None:
        source=Path(explicit).resolve()
    elif manifest.exists():
        source=Path(json.loads(manifest.read_text(encoding='utf-8'))['index'])
        if not source.is_absolute():source=base/source
        source=source.resolve()
    else:
        source=base/'index.sqlite'
    if not source.is_file():raise FileNotFoundError(f'continuation source missing: {source}')
    return source


def prepare_state_copy(source,destination):
    source=Path(source).resolve();destination=Path(destination).resolve()
    receipt=destination.with_name('state-source-receipt.json')
    if destination.exists():
        if not receipt.exists():raise ValueError('existing experiment has no source receipt; select a new output folder')
        saved=json.loads(receipt.read_text(encoding='utf-8'))
        if saved['source']!=str(source):raise ValueError('experiment source changed; select a new output folder')
        return saved
    destination.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(source.as_uri()+'?mode=ro',uri=True) as src:
        with sqlite3.connect(destination) as dest:src.backup(dest)
    saved=dict(source=str(source),destination=str(destination),method='sqlite_backup',source_unchanged=True)
    atomic(receipt,saved)
    return saved
