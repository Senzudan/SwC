def f(items):
    return {item: items.count(item) for item in dict.fromkeys(items)}
