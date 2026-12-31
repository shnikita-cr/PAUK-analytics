"""Train temporal GraphSAGE on annual coauthor graphs."""
import hashlib
import json
import os
from collections import Counter
from functools import lru_cache

import networkx as nx
import numpy as np
import pandas as pd
from feature_matrix import OUT
from historical_graph import AUTHOR_FIELDS, annual_features, graph_key
from matrix_sources import sources
from research_experiments import scores_for, threshold
from scipy import sparse
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

NO_STRUCTURE = "GNN-no-structure"
VARIANTS = {"GNN-G": [], "GNN-G+A": [*AUTHOR_FIELDS],
            "GNN-G+S": ["publication_count", "publication_year_span", "citations_to_year"],
            "GNN-G+A+S": [*AUTHOR_FIELDS, "publication_count", "publication_year_span", "citations_to_year"],
            "GNN-G+GH+A+S": [*AUTHOR_FIELDS, "publication_count", "publication_year_span", "citations_to_year",
                            "age_years", "forks_to_year", "commits_to_year", "stars_to_year"],
            NO_STRUCTURE: []}
SEEDS = (42, 43, 44)


def save_snapshot(path, graph, papers, authors, links, repo_ids):
    nodes = sorted(graph)
    node_index = {node: i for i, node in enumerate(nodes)}
    memberships = [(rid, sorted(set().union(*(authors[pid] for pid in links[rid] if pid in papers))))
                   for rid in repo_ids]
    signature = hashlib.sha256(json.dumps([graph_key(graph), memberships, [(pid, sorted(authors[pid])) for pid in sorted(papers)]],
                                         sort_keys=True).encode()).hexdigest()
    marker = path / "manifest.json"
    if marker.exists() and json.loads(marker.read_text())["signature"] == signature:
        return
    path.mkdir(parents=True, exist_ok=True)
    marker.unlink(missing_ok=True)
    if nodes:
        adj = nx.to_scipy_sparse_array(graph, nodelist=nodes, weight="weight", format="csr", dtype=float)
        strength = np.asarray(adj.sum(axis=1)).ravel()
        adj = sparse.diags(1 / np.maximum(strength, 1e-12)) @ adj
    else:
        adj = sparse.csr_matrix((0, 0))
    rows, cols, values = [], [], []
    for i, (_, people) in enumerate(memberships):
        present = [node_index[p] for p in people if p in node_index]
        rows.extend([i] * len(present))
        cols.extend(present)
        values.extend([1 / len(present)] * len(present) if present else [])
    pool = sparse.csr_matrix((values, (rows, cols)), shape=(len(repo_ids), len(nodes)))
    counts = Counter(p for pid in papers for p in authors[pid])
    x = np.array([[1., np.log1p(graph.degree(p)), np.log1p(graph.degree(p, weight="weight")),
                   np.log1p(counts[p])] for p in nodes], dtype=np.float32).reshape(-1, 4)
    sparse.save_npz(path / "adj.npz", adj.tocsr().astype(np.float32))
    sparse.save_npz(path / "pool.npz", pool.astype(np.float32))
    np.save(path / "nodes.npy", x)
    marker.write_text(json.dumps({"signature": signature, "repo_ids": repo_ids}), encoding="utf-8")


def prepare_snapshots(data, years, root):
    repo_ids = sorted(r["id"] for r in data["repositories"])
    for year, _, graph, papers, authors, links in annual_features(
            data, years, OUT / ".cache" / "annual_graph", include_graph=True):
        save_snapshot(root / str(year), graph, papers, authors, links, repo_ids)


def tensor_graph(path, torch, device):
    def convert(matrix):
        coo = matrix.tocoo()
        indices = torch.tensor(np.vstack((coo.row, coo.col)), dtype=torch.long, device=device)
        values = torch.tensor(coo.data, dtype=torch.float32, device=device)
        return torch.sparse_coo_tensor(indices, values, coo.shape, device=device).coalesce()

    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    x = torch.tensor(np.load(path / "nodes.npy"), device=device)
    return (convert(sparse.load_npz(path / "adj.npz")), convert(sparse.load_npz(path / "pool.npz")),
            x, {rid: i for i, rid in enumerate(manifest["repo_ids"])})


def network(torch, extra):
    class GraphSAGE(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.first = torch.nn.Linear(8, 32)
            self.second = torch.nn.Linear(64, 32)
            self.head = torch.nn.Sequential(torch.nn.Linear(32 + extra, 32), torch.nn.ReLU(),
                                            torch.nn.Dropout(.2), torch.nn.Linear(32, 1))

        def forward(self, adj, pool, x, features, indices):
            h = torch.relu(self.first(torch.cat((x, torch.sparse.mm(adj, x)), dim=1)))
            h = torch.relu(self.second(torch.cat((h, torch.sparse.mm(adj, h)), dim=1)))
            team = torch.sparse.mm(pool, h)[indices]
            return self.head(torch.cat((team, features), dim=1)).squeeze(1)

    return GraphSAGE()


def run_target(frame, target, variant, seed, root, torch, device, epochs, variants=VARIANTS):
    fields = variants[variant]
    outputs, predictions = [], []

    @lru_cache(maxsize=2)
    def graph_at(year):
        return tensor_graph(root / str(year), torch, device)

    def fit(train, test):
        torch.manual_seed(seed)
        prep = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler())
        if fields:
            prep.fit(train[fields])

        def batch(part, year, training):
            adj, pool, nodes, index = graph_at(int(year))
            x = nodes.clone()
            if variant == "GNN-G":
                x[:, 3] = 0
            if variant == NO_STRUCTURE:
                # No adjacency and no degree features; the author-count column stays.
                adj = adj * 0
                x[:, 1:3] = 0
            ids = torch.tensor([index[rid] for rid in part.repo_id], dtype=torch.long, device=device)
            values = prep.transform(part[fields]) if fields else np.empty((len(part), 0))
            features = torch.tensor(values, dtype=torch.float32, device=device)
            logits = model(adj, pool, x, features, ids)
            if training:
                labels = torch.tensor(part[target].to_numpy(dtype=np.float32), device=device)
                return logits, labels
            return torch.sigmoid(logits).detach().cpu().numpy()

        model = network(torch, len(fields)).to(device)
        optimizer = torch.optim.AdamW(model.parameters(), lr=.003, weight_decay=.01)
        positives = train[target].sum()
        loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor(
            (len(train) - positives) / positives, dtype=torch.float32, device=device))
        for _ in range(epochs):
            model.train()
            for year, part in train.groupby("year", sort=True):
                optimizer.zero_grad()
                logits, labels = batch(part, year, True)
                loss_fn(logits, labels).backward()
                optimizer.step()
        model.eval()
        with torch.no_grad():
            return batch(test, test.year.iloc[0], False)

    valid = frame[frame[target].notna()]
    for year in sorted(valid.year.unique()):
        train, test = valid[valid.year < year], valid[valid.year == year]
        if train[target].nunique() < 2 or test.empty:
            continue
        last = train.year.max()
        inner, validation = train[train.year < last], train[train.year == last]
        cutoff, cutoff_source = .5, "fixed"
        if inner[target].nunique() == 2 and validation[target].nunique() == 2:
            cutoff = threshold(validation[target].astype(int), fit(inner, validation))
            cutoff_source = "validation"
        scores = fit(train, test)
        y = test[target].astype(int)
        outputs.append({"target": target, "fold": str(year), "model": f"graphsage_seed_{seed}",
                        "features": variant, "train_rows": len(train), "test_rows": len(test),
                        "positives": int(y.sum()), "prevalence": y.mean(), "threshold_source": cutoff_source, **scores_for(y, scores, cutoff)})
        predictions.extend({"repo_id": rid, "target": target, "fold": str(year),
                            "model": f"graphsage_seed_{seed}", "features": variant,
                            "actual": int(actual), "score": float(score)}
                           for rid, actual, score in zip(test.repo_id, y, scores, strict=True))
    return outputs, predictions


def main():
    import torch

    frame = pd.read_csv(OUT / "temporal_dataset.csv", dtype={"repo_id": str})
    years = sorted(frame.year.unique())
    root = OUT / ".cache" / "gnn_snapshots"
    prepare_snapshots(sources(), years, root)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    epochs = int(os.environ.get("PAUK_GNN_EPOCHS", "10"))
    metrics, predictions = [], []
    for target in (c for c in frame if c.startswith("target_")):
        for variant in VARIANTS:
            for seed in SEEDS:
                rows, scores = run_target(frame, target, variant, seed, root, torch, device, epochs)
                metrics.extend(rows)
                predictions.extend(scores)
                print(f"{target} {variant} seed={seed}", flush=True)
    pd.DataFrame(metrics).to_csv(OUT / "gnn_metrics.csv", index=False)
    pd.DataFrame(predictions).to_csv(OUT / "gnn_predictions.csv", index=False)
    (OUT / "gnn_status.json").write_text(json.dumps({"status": "complete", "epochs": epochs,
                                                     "seeds": SEEDS, "device": device}), encoding="utf-8")


if __name__ == "__main__":
    main()
