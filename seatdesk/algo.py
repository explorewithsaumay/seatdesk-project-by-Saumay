"""Algorithms toolkit and cosine similarity (standard library only)."""
import math


def merge_sorted(a, b, key=lambda x: x):
    """Merge two lists already sorted by key into one sorted list in O(n + m) time.

    When two elements have equal keys, the element from `a` is placed first.
    """
    result = []
    i = 0
    j = 0
    len_a = len(a)
    len_b = len(b)
    while i < len_a and j < len_b:
        if key(a[i]) <= key(b[j]):
            result.append(a[i])
            i += 1
        else:
            result.append(b[j])
            j += 1
    while i < len_a:
        result.append(a[i])
        i += 1
    while j < len_b:
        result.append(b[j])
        j += 1
    return result


def second_highest_fare(fares):
    """Return the second-largest distinct value in fares in O(n) time, or None."""
    largest = None
    second = None
    for fare in fares:
        if largest is None or fare > largest:
            if largest is not None and fare != largest:
                second = largest
            largest = fare
        elif fare != largest and (second is None or fare > second):
            second = fare
    return second


def duplicate_bookings(bookings):
    """Return sorted (passenger_id, trip_id) pairs that occur more than once."""
    counts = {}
    for booking in bookings:
        pair = (booking["passenger_id"], booking["trip_id"])
        counts[pair] = counts.get(pair, 0) + 1
    return sorted(pair for pair, count in counts.items() if count > 1)


def pairs_for_budget_nested(fares, budget):
    """Find index pairs (i, j) with i < j and fares[i] + fares[j] == budget in O(n^2)."""
    pairs = []
    comparisons = 0
    n = len(fares)
    for i in range(n):
        for j in range(i + 1, n):
            comparisons += 1
            if fares[i] + fares[j] == budget:
                pairs.append((i, j))
    return pairs, comparisons


def pairs_for_budget_hashed(fares, budget):
    """Find index pairs (i, j) with i < j and fares[i] + fares[j] == budget using a dict."""
    seen = {}
    pairs = []
    lookups = 0
    for j, fare in enumerate(fares):
        lookups += 1
        complement = budget - fare
        if complement in seen:
            for i in seen[complement]:
                pairs.append((i, j))
        seen.setdefault(fare, []).append(j)
    pairs.sort()
    return pairs, lookups


def cosine_similarity(a, b):
    """Compute cosine similarity between two numeric vectors without external libraries."""
    dot = sum(x * y for x, y in zip(a, b))
    mag_a = math.sqrt(sum(x * x for x in a))
    mag_b = math.sqrt(sum(y * y for y in b))
    if mag_a == 0.0 or mag_b == 0.0:
        return 0.0
    return dot / (mag_a * mag_b)
