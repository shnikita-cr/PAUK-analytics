"""Disk checkpoints for graph operations and bounded CSV assembly."""

import csv
import hashlib
import json
import shutil
from pathlib import Path
from time import perf_counter

import networkx as nx


def graph_keys(graph):
    """Return process-stable topology and weighted-graph fingerprints.

    NetworkX preserves insertion order, but graph construction can inherit
    randomized set iteration. Sorting node and edge identities prevents a new
    Python process from producing a different cache key for the same graph.
    """
    nodes = sorted(graph, key=repr)
    topology = hashlib.sha256(
        repr((nx.__version__, graph.is_directed(), nodes)).encode("utf-8")
    )
    weights = hashlib.sha256()
    edges = []
    for source, target, attributes in graph.edges(data=True):
        if not graph.is_directed() and repr(source) > repr(target):
            source, target = target, source
        edges.append((source, target, attributes["weight"]))
    edges.sort(key=lambda edge: (repr(edge[0]), repr(edge[1])))
    for source, target, weight in edges:
        identity = repr((source, target)).encode("utf-8")
        topology.update(identity)
        topology.update(b"\n")
        weights.update(identity)
        weights.update(b"\0")
        weights.update(repr(weight).encode("utf-8"))
        weights.update(b"\n")
    key = topology.hexdigest()
    weights.update(key.encode("ascii"))
    return key, weights.hexdigest()


def memo(directory, key, operation, calculate):
    if directory is None:
        return calculate()
    path = Path(directory) / key / f"{operation}.json"
    if path.exists():
        print(f"  {operation} cached", flush=True)
        return json.loads(path.read_text(encoding="utf-8"))
    started = perf_counter()
    print(f"  {operation}", flush=True)
    value = calculate()
    print(f"  {operation}: {perf_counter() - started:.1f}s", flush=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(value, stream)
    temporary.replace(path)
    return value


def write_rows(path, rows, columns):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        writer.writerows(rows)


def merge_csv(paths, destination):
    """Merge shards with differing optional columns without loading a table."""
    paths = [p for p in paths if p.exists() and p.stat().st_size > 1]
    fields = []
    for path in paths:
        with path.open(encoding="utf-8", newline="") as stream:
            for field in next(csv.reader(stream), []):
                if field not in fields:
                    fields.append(field)
    temporary = destination.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        if fields:
            writer.writerow(fields)
        for path in paths:
            with path.open(encoding="utf-8", newline="") as source:
                header = next(csv.reader(source), [])
                if header == fields:
                    shutil.copyfileobj(source, output)
                else:
                    reader = csv.DictReader(source, fieldnames=header)
                    csv.DictWriter(output, fieldnames=fields).writerows(reader)
    temporary.replace(destination)


def operation_directory(root):
    """Import compatible graph-keyed legacy operations without moving old caches."""
    target = root / 'operations-v1'
    target.mkdir(parents=True, exist_ok=True)
    marker = target / "legacy-imported"
    if marker.exists():
        return target
    for legacy in sorted(root.glob('*/shared')):
        for entry in legacy.iterdir():
            if entry.name.startswith('distances-'):
                destination = target / entry.name
                destination.mkdir(exist_ok=True)
                for source in entry.iterdir():
                    if source.is_file() and source.suffix in {'.csv', '.parquet'}:
                        path = destination / source.name
                        if not path.exists():
                            try:
                                path.hardlink_to(source)
                            except OSError:
                                shutil.copy2(source, path)
            elif len(entry.name) == 64 and entry.is_dir():
                for source in entry.glob('*.json'):
                    if source.stem not in {'pagerank', 'core_number', 'clustering', 'components'} and not source.stem.startswith('louvain-'):
                        continue
                    path = target / entry.name / source.name
                    path.parent.mkdir(exist_ok=True)
                    if not path.exists():
                        shutil.copy2(source, path)
    marker.touch()
    return target
