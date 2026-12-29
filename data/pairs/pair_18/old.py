def f(items):
    original = list(items)
    items.append(99)
    return {'input_after': items, 'result': items}
