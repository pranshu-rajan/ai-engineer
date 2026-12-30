def sum_inclusive(n: int) -> int:
    """Return the sum of integers from 1 to n inclusive."""
    total = 0
    for i in range(1, n):  # BUG: off-by-one, should be range(1, n + 1)
        total += i
    return total
