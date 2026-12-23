"""Chronological blocks with complete groups and optional future-label purging."""
import numpy as np
import pandas as pd

BLOCKS = ("train", "validation", "calibration", "test")


def split_labels(groups, fractions):
    if len(fractions) != len(BLOCKS) or not np.isclose(sum(fractions), 1) or min(fractions) <= 0:
        raise ValueError("Provide four positive fractions summing to one")
    unique = pd.Index(groups.drop_duplicates()).sort_values()
    cuts = (np.cumsum(fractions[:-1]) * len(unique)).astype(int)
    if len(set([0, *cuts, len(unique)])) != len(BLOCKS) + 1:
        raise ValueError("Too few groups for four chronological blocks")
    mapping = {group: block for block, chunk in zip(BLOCKS, np.split(unique.to_numpy(), cuts), strict=True)
               for group in chunk}
    return groups.map(mapping)


def horizon_mask(times, labels, minutes):
    lookup = pd.Series(labels.to_numpy(), index=times)
    future = (times + pd.Timedelta(minutes=minutes)).map(lookup)
    return future.eq(labels)
