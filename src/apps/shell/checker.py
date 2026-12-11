"""Topshiriqni tekshiruvchi.

`target_structure` formati:
    "nom": "matn"     → fayl bo'lishi va mazmuni aynan shu bo'lishi kerak
    "nom": null       → fayl bo'lishi yetarli
    "nom/": {} yoki "nom": {...}  → papka (ichidagilari bilan)
    "nom": {"$type": "file", "$content": null, "$mode": "755"}  → ruxsat sharti bilan fayl
    papka ichida "$mode": "700"   → papkaning ruxsati

Natija True/False emas, farqlar ro'yxati: jonli progress va `task hint` shundan foydalanadi.
"""

import re

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def _is_file_spec(raw_name, spec):
    if raw_name.endswith("/"):
        return False
    if spec is None or isinstance(spec, str):
        return True
    return isinstance(spec, dict) and spec.get("$type") == "file"


def _mode_ok(node, mode):
    return mode is None or node["mode"] == int(str(mode), 8)


def check_structure(vfs, base_path, target):
    done = total = 0
    missing = []

    def walk(path, spec_dict, prefix, parent_ok):
        nonlocal done, total
        for raw_name, spec in spec_dict.items():
            if raw_name.startswith("$"):
                continue
            name = raw_name.rstrip("/")
            rel = prefix + name
            child_path = f"{path}/{name}"
            total += 1
            is_file = _is_file_spec(raw_name, spec)
            if not parent_ok:
                if not is_file and isinstance(spec, dict):
                    walk(child_path, spec, rel + "/", False)
                continue
            node = vfs.lookup_raw(child_path)
            if is_file:
                if node is None:
                    missing.append(f"`{rel}` fayli yo'q")
                    continue
                if node["type"] != "file":
                    missing.append(f"`{rel}` papka emas, fayl bo'lishi kerak")
                    continue
                content = spec.get("$content") if isinstance(spec, dict) else spec
                if content is not None and node["content"].strip() != content.strip():
                    missing.append(f"`{rel}` faylining mazmuni kutilganidan farq qiladi")
                    continue
                mode = spec.get("$mode") if isinstance(spec, dict) else None
                if not _mode_ok(node, mode):
                    missing.append(f"`{rel}` ruxsatlari {mode} bo'lishi kerak (hozir {node['mode']:o})")
                    continue
                done += 1
            else:
                children = spec if isinstance(spec, dict) else {}
                ok = node is not None and node["type"] == "dir"
                if node is None:
                    missing.append(f"`{rel}/` papkasi yo'q")
                elif not ok:
                    missing.append(f"`{rel}` fayl emas, papka bo'lishi kerak")
                elif not _mode_ok(node, children.get("$mode")):
                    missing.append(f"`{rel}/` ruxsatlari {children['$mode']} bo'lishi kerak (hozir {node['mode']:o})")
                else:
                    done += 1
                walk(child_path, children, rel + "/", ok)

    walk(base_path.rstrip("/"), target or {}, "", True)
    return done, total, missing


MODE_RE = re.compile(r"[0-7]{3,4}")
MAX_TARGET_NODES = 500
MAX_TARGET_DEPTH = 20


def validate_target(target):
    """Admin yoki import'dan kelgan strukturani tekshiradi. Xato bo'lsa ValueError (o'zbekcha matn)."""
    if not isinstance(target, dict):
        raise ValueError("Struktura JSON obyekt bo'lishi kerak, masalan {\"papka/\": {}}")
    count = 0

    def check_mode(mode, where):
        if not isinstance(mode, (str, int)) or not MODE_RE.fullmatch(str(mode)):
            raise ValueError(f"{where}: $mode noto'g'ri ({mode!r}), masalan \"755\" bo'lishi kerak")

    def walk(spec_dict, prefix, depth):
        nonlocal count
        if depth > MAX_TARGET_DEPTH:
            raise ValueError(f"Struktura juda chuqur (ko'pi bilan {MAX_TARGET_DEPTH} daraja)")
        for raw_name, spec in spec_dict.items():
            if raw_name.startswith("$"):
                if raw_name != "$mode" or depth == 0:
                    raise ValueError(f"`{prefix or '/'}`: noma'lum kalit {raw_name}")
                check_mode(spec, f"`{prefix}`")
                continue
            name = raw_name[:-1] if raw_name.endswith("/") else raw_name
            rel = prefix + name
            if not name or "/" in name or name in (".", ".."):
                raise ValueError(f"Noto'g'ri nom: {raw_name!r}")
            count += 1
            if count > MAX_TARGET_NODES:
                raise ValueError(f"Strukturada juda ko'p element (ko'pi bilan {MAX_TARGET_NODES})")
            if raw_name.endswith("/") and not isinstance(spec, dict):
                raise ValueError(f"`{rel}/` papka, qiymati {{}} bo'lishi kerak")
            if spec is None or isinstance(spec, str):
                continue
            if not isinstance(spec, dict):
                raise ValueError(f"`{rel}`: qiymat matn, null yoki obyekt bo'lishi kerak ({type(spec).__name__} emas)")
            if spec.get("$type") == "file":
                if raw_name.endswith("/"):
                    raise ValueError(f"`{rel}/`: papka nomiga $type qo'yib bo'lmaydi")
                extra = set(spec) - {"$type", "$content", "$mode"}
                if extra:
                    raise ValueError(f"`{rel}`: faylda ortiqcha kalitlar: {', '.join(sorted(extra))}")
                if not (spec.get("$content") is None or isinstance(spec["$content"], str)):
                    raise ValueError(f"`{rel}`: $content matn yoki null bo'lishi kerak")
                if "$mode" in spec:
                    check_mode(spec["$mode"], f"`{rel}`")
                continue
            if "$type" in spec:
                raise ValueError(f"`{rel}`: $type faqat \"file\" bo'lishi mumkin")
            walk(spec, rel + "/", depth + 1)

    walk(target, "", 0)


def normalize_output(text):
    text = ANSI_RE.sub("", text or "")
    return "\n".join(line.rstrip() for line in text.strip().splitlines())


def evaluate(vfs, base_path, target, expected_output=None, last_output=None):
    done, total, missing = check_structure(vfs, base_path, target)
    if expected_output:
        total += 1
        if last_output is not None and normalize_output(last_output) == normalize_output(expected_output):
            done += 1
        else:
            missing.append("Oxirgi buyruq natijasi kutilgan javobga mos emas")
    return {"ok": not missing, "done": done, "total": total, "missing": missing}


def format_target(target, indent=0):
    """Topshiriq strukturasini o'qish uchun qulay daraxt ko'rinishiga keltiradi."""
    lines = []
    for raw_name, spec in (target or {}).items():
        if raw_name.startswith("$"):
            continue
        name = raw_name.rstrip("/")
        pad = "  " * indent
        if _is_file_spec(raw_name, spec):
            content = spec.get("$content") if isinstance(spec, dict) else spec
            mode = spec.get("$mode") if isinstance(spec, dict) else None
            extra = []
            if content is not None:
                extra.append(f"mazmuni: \"{content}\"")
            if mode:
                extra.append(f"ruxsat: {mode}")
            lines.append(f"{pad}📄 {name}" + (f"  ({', '.join(extra)})" if extra else ""))
        else:
            children = spec if isinstance(spec, dict) else {}
            mode = children.get("$mode")
            lines.append(f"{pad}📁 {name}/" + (f"  (ruxsat: {mode})" if mode else ""))
            lines.extend(format_target(children, indent + 1))
    return lines
