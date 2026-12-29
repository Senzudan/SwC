def f(data):
    result = dict(data)
    result.setdefault('mode', 'safe')
    return result
