"""Token disimpan di keyring sistem. Tanpa keyring, token hanya hidup selama sesi."""
try:
    import gi

    gi.require_version("Secret", "1")
    from gi.repository import Secret

    _SCHEMA = Secret.Schema.new("org.raarion.raam", Secret.SchemaFlags.NONE,
                                {"provider": Secret.SchemaAttributeType.STRING})
except (ImportError, ValueError):
    Secret = None


def load(provider):
    if Secret:
        try:
            return Secret.password_lookup_sync(_SCHEMA, {"provider": provider}, None)
        except Exception:  # keyring tidak berjalan
            return None
    return None


def save(provider, token):
    if not Secret:
        return False
    try:
        return Secret.password_store_sync(_SCHEMA, {"provider": provider}, Secret.COLLECTION_DEFAULT,
                                          f"RAAM: {provider}", token, None)
    except Exception:
        return False


def clear(provider):
    if Secret:
        try:
            Secret.password_clear_sync(_SCHEMA, {"provider": provider}, None)
        except Exception:
            pass
