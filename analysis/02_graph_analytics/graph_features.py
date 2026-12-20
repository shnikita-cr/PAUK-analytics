"""Snapshot node and repository feature tables."""
import pandas as pd

METRICS = ('degree', 'strength', 'pagerank', 'betweenness', 'core_number',
           'clustering', 'neighbor_communities')
DISTANCES = ('reachable_count', 'reachable_ratio', 'mean_distance', 'median_distance',
             'std_distance', 'max_distance', 'harmonic_centrality')


def node_features(metrics, distances):
    keys = ['graph', 'node_id']
    result = metrics.copy()
    if distances.empty:
        distances = pd.DataFrame(columns=keys + ['scope', 'distance_type', *DISTANCES])
    for field in ('community_id', 'component_id'):
        result[field.replace('_id', '_size')] = result.groupby(['graph', field])[field].transform('size')
    for kind in ('hops', 'inverse_weight'):
        part = distances.loc[(distances.scope == 'all') & (distances.distance_type == kind),
                             keys + list(DISTANCES)]
        result = result.merge(part.rename(columns={c: f'{kind}_{c}' for c in DISTANCES}),
                              on=keys, how='left', validate='one_to_one')
    return result.assign(eligible_for_prediction=False)


def repository_features(data, teams, nodes):
    result = pd.DataFrame(teams).drop(columns=['stars_num', 'forks_num'], errors='ignore')
    if result.empty:
        return result
    for graph in ('repositories_authors', 'repositories_developers'):
        part = nodes.loc[nodes.graph == graph].set_index('node_id')
        fields = numeric_fields(part)
        result = result.merge(part[fields].add_prefix(f'{graph}_'), left_on='node_id',
                              right_index=True, how='left', validate='one_to_one')
    rows = []
    for repo in result.node_id:
        authors = data.repo_authors.get(repo, set())
        developers = data.developers.get(repo, set())
        rows.append({'node_id': repo, **{'authors': authors, 'developers': developers,
                                       'union': authors | developers}})
    for graph in ('coauthors', 'coauthors_fractional', 'coauthors_small', 'codevelopers'):
        part = nodes.loc[nodes.graph == graph].set_index('node_id')
        fields = numeric_fields(part)
        for role in ('authors', 'developers', 'union'):
            prefix = f'{graph}_{role}_'
            records = []
            for row in rows:
                selected = part.reindex(sorted(row[role]))
                values = selected[fields]
                stats = values.agg(['mean', 'median', 'max', 'std'])
                record = {f'{prefix}{field}_{stat}': stats.loc[stat, field]
                          for field in fields for stat in stats.index}
                record[prefix + 'coverage'] = len(part.index.intersection(row[role])) / len(row[role]) if row[role] else None
                record[prefix + 'community_count'] = selected.community_id.nunique()
                records.append(record)
            result = pd.concat([result, pd.DataFrame(records, index=result.index)], axis=1)
    return result.assign(time_basis='snapshot', eligible_for_prediction=False)


def numeric_fields(frame):
    return [c for c in (*METRICS, 'community_size', 'component_size',
                        *(f'{kind}_{field}' for kind in ('hops', 'inverse_weight') for field in DISTANCES))
            if c in frame]
