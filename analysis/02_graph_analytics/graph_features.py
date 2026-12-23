"""Node metrics and distance statistics for the current capture."""
import pandas as pd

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
    return result

