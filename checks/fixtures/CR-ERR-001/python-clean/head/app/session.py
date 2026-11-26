def persist(tab):
    try:
        save(tab)
    except OSError as exc:
        raise SaveError(exc)
    return tab
