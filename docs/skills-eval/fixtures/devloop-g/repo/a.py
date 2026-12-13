from client import sign


def add(a, b):
    return a + b


def describe(a, b):
    total = add(a, b)
    return {"sum": total, "signature": sign(str(total))}
