def f(items):
    original = list(items)
    result = original + [99]
    return {'input_after': original, 'result': result}
