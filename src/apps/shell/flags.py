"""Umumiy flag tahlilchisi: -rf, -n 5, -n5, --, --long, --long=qiymat."""

from .errors import UsageError


def parse(args, short="", value_opts="", long=None):
    """(opts, qolgan_argumentlar) qaytaradi.

    short      — qiymatsiz qisqa flaglar, masalan "rfv";
    value_opts — qiymat oladigan qisqa flaglar, masalan "n";
    long       — uzun nomlar xaritasi, masalan {"recursive": "r"}.
    Flaglar argumentlardan keyin ham kelishi mumkin (GNU uslubi).
    """
    long = long or {}
    opts = {}
    rest = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--":
            rest.extend(args[i + 1:])
            break
        if arg.startswith("--") and len(arg) > 2:
            name, has_value, value = arg[2:].partition("=")
            key = long.get(name)
            if key is None:
                raise UsageError(f"unrecognized option '{arg}'")
            if key in value_opts:
                if not has_value:
                    if i + 1 >= len(args):
                        raise UsageError(f"option '--{name}' requires an argument")
                    i += 1
                    value = args[i]
                opts[key] = value
            else:
                opts[key] = True
        elif arg.startswith("-") and len(arg) > 1:
            j = 1
            while j < len(arg):
                ch = arg[j]
                if ch in value_opts:
                    value = arg[j + 1:]
                    if not value:
                        if i + 1 >= len(args):
                            raise UsageError(f"option requires an argument -- '{ch}'")
                        i += 1
                        value = args[i]
                    opts[ch] = value
                    break
                if ch not in short:
                    raise UsageError(f"invalid option -- '{ch}'")
                opts[ch] = True
                j += 1
        else:
            rest.append(arg)
        i += 1
    return opts, rest
