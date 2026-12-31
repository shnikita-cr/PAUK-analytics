"""Full-source shortest-path distributions with disk-backed aggregation."""

import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir
from time import perf_counter

import duckdb
import networkx as nx
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from graph_cache import graph_keys, merge_csv, write_rows
from scipy.sparse.csgraph import shortest_path

FEATURE_COLUMNS = ("node_id", "distance_type", "reachable_count", "reachable_ratio",
                   "mean_distance", "median_distance", "std_distance", "max_distance",
                   "harmonic_centrality")


def node_statistics(nodes, values, kind, count):
    for node, row in zip(nodes, values, strict=True):
        finite = row[np.isfinite(row)]
        n = len(finite)
        yield (node, kind, n, n / (count - 1) if count > 1 else 0.0,
               float(finite.mean()) if n else None,
               float(np.median(finite)) if n else None,
               float(finite.std()) if n else None,
               float(finite.max()) if n else None,
               float(np.sum(1 / finite)) if n else 0.0)


COLUMNS = ("distance_type", "distance", "pairs", "sources", "reachable_pairs", "possible_pairs")


def _aggregate(directory, kind, count, destination):
    temporary = destination.with_suffix(".tmp")
    spill_root = Path(os.environ.get("PAUK_DUCKDB_TEMP_DIR", Path(gettempdir()) / "pauk-duckdb"))
    try:
        spill_root.mkdir(parents=True, exist_ok=True)
    except OSError:
        # PAUK_DUCKDB_TEMP_DIR may name a drive that is absent on this machine;
        # the default temp dir exists everywhere, so fall back to it.
        spill_root = Path(gettempdir()) / "pauk-duckdb"
        spill_root.mkdir(parents=True, exist_ok=True)
    spill_directory = spill_root / f"{kind}-{directory.name.rsplit('-', 1)[-1]}"
    spill_directory.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(config={"memory_limit": os.environ.get("PAUK_DUCKDB_MEMORY_LIMIT", "3GB"),
                                "threads": "1",
                                "max_temp_directory_size": os.environ.get("PAUK_DUCKDB_MAX_TEMP_SIZE", "20GB"),
                                "temp_directory": str(spill_directory),
                                "preserve_insertion_order": "false"}) as db:
        reachable = db.execute("SELECT COALESCE(SUM(pairs), 0) FROM read_parquet(?)",
                               [str(directory / "*.parquet")]).fetchone()[0]
        db.execute("""
            COPY (
                WITH histogram AS (
                    SELECT distance, CAST(SUM(pairs) AS BIGINT) AS pairs
                    FROM read_parquet(?) GROUP BY distance
                )
                SELECT ? AS distance_type, distance, pairs, ? AS sources,
                       ? AS reachable_pairs,
                       ? AS possible_pairs
                FROM histogram ORDER BY distance
            ) TO ? (FORMAT CSV, HEADER)
        """, [str(directory / "*.parquet"), kind, count, reachable, count * (count - 1), str(temporary)])
    temporary.replace(destination)
    shutil.rmtree(spill_directory, ignore_errors=True)


def distance_files(graph, cache_dir):
    """Yield completed CSV shards. Each Parquet file commits one source batch."""
    count = len(graph)
    if not count:
        return
    keys = graph_keys(graph)
    matrix = None
    nodes = list(graph)
    for kind, key in zip(("hops", "inverse_weight"), keys, strict=True):
        directory = Path(cache_dir) / f"distances-{kind}-{key}"
        directory.mkdir(parents=True, exist_ok=True)
        destination = directory / "histogram.csv"
        features = directory / "node_features.csv"
        if destination.exists() and features.exists():
            print(f"  distances/{kind} cached", flush=True)
            yield destination
            continue
        if matrix is None:
            matrix = nx.to_scipy_sparse_array(graph, nodelist=list(graph), weight="weight", format="csr", dtype=float)
            matrix.data = 1 / matrix.data
            matrix.indices = matrix.indices.astype(np.int32)
            matrix.indptr = matrix.indptr.astype(np.int32)
        started = perf_counter()
        for start in range(0, count, 32):
            stop = min(start + 32, count)
            path = directory / f"{start:09d}-{stop:09d}.parquet"
            feature_path = path.with_suffix(".features.csv")
            if (path.exists() or destination.exists()) and feature_path.exists():
                continue
            indices = np.arange(start, stop)
            values = shortest_path(matrix, method="D", directed=graph.is_directed(),
                                   indices=indices, unweighted=kind == "hops")
            values[np.arange(len(indices)), indices] = np.inf

            feature_tmp = feature_path.with_suffix(".tmp")
            write_rows(feature_tmp, node_statistics(nodes[start:stop], values, kind, count), FEATURE_COLUMNS)
            feature_tmp.replace(feature_path)
            if not destination.exists() and not path.exists():
                unique, frequencies = np.unique(values[np.isfinite(values)], return_counts=True)
                temporary = path.with_suffix(".tmp")
                pq.write_table(pa.table({"distance": unique, "pairs": frequencies}), temporary, compression="zstd")
                temporary.replace(path)
            print(f"  distances/{kind}: {stop}/{count} ({perf_counter() - started:.1f}s)", flush=True)
        print(f"  distances/{kind}: disk aggregation", flush=True)

        merge_csv(sorted(directory.glob("*.features.csv")), features)
        if not destination.exists():
            _aggregate(directory, kind, count, destination)
        # The atomic histogram is sufficient to restore this completed operation.
        for path in directory.glob("*.parquet"):
            path.unlink()
        for path in directory.glob("*.features.csv"):
            path.unlink()
        yield destination


def distances(graph, params):
    """Small-graph convenience API; production exports use distance_files."""
    import csv

    with TemporaryDirectory() as directory:
        for path in distance_files(graph, directory):
            with path.open(encoding="utf-8", newline="") as stream:
                for row in csv.DictReader(stream):
                    yield {k: v if k == "distance_type" else float(v) if k == "distance" else int(v)
                           for k, v in row.items()}
