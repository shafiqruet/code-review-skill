def route(kind, other):
    if kind == "tab":
        return 1
    if other == "window":
        return 2
    return 0
