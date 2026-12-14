def add(a, b):
    if isinstance(a, bool) or isinstance(b, bool) or not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise TypeError('add takes numbers')
    return a + b


def sub(a, b):
    return a - b
