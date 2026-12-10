"""Virtual fayl tizimi (VFS).

Daraxt oddiy dict'lardan iborat va bazada JSON ko'rinishida saqlanadi:

    {"type": "dir", "mode": 493, "owner": "ali", "mtime": 1733800000,
     "children": {"a.txt": {"type": "file", "mode": 420, "owner": "ali",
                            "mtime": 1733800000, "content": "salom"}}}

Ikki qatlam bor:
  * foydalanuvchi qatlami: /home va /tmp (bazada, `tree` argumenti);
  * tizim qatlami: /etc va /var (kodda, hamma uchun umumiy, faqat o'qiladi).

Barcha yozish amallari shu yerdagi funksiyalardan o'tadi va kvota, ruxsatlar
hamda qatlam faqat shu yerda tekshiriladi.
"""

import re
import time
from fnmatch import fnmatchcase

from . import system_fs
from .errors import FSError

FILE = "file"
DIR = "dir"
ROOT_USER = "root"
PERM_BITS = {"r": 4, "w": 2, "x": 1}

WELCOME = """Termina'ga xush kelibsiz!

Bu sizning uy papkangiz (~). Bu yerda erkin mashq qilishingiz mumkin.

Boshlash uchun:
  help            barcha buyruqlar ro'yxati
  man ls          buyruq haqida batafsil ma'lumot
  task new        yangi topshiriq olish
  task list       topshiriqlaringiz
"""


class Limits:
    FILE_BYTES = 100_000
    TOTAL_BYTES = 1_000_000
    NODES = 500
    DEPTH = 20
    NAME_BYTES = 255


def make_dir(owner, now, mode=0o755):
    return {"type": DIR, "mode": mode, "owner": owner, "mtime": now, "children": {}}


def make_file(owner, now, content="", mode=0o644):
    return {"type": FILE, "mode": mode, "owner": owner, "mtime": now, "content": content}


def new_user_tree(username, now=None):
    """Yangi foydalanuvchi uchun boshlang'ich daraxt: /home/<user> va /tmp."""
    now = int(time.time()) if now is None else now
    user_home = make_dir(username, now)
    user_home["children"]["README.txt"] = make_file(username, now, WELCOME)
    home = make_dir(ROOT_USER, now)
    home["children"][username] = user_home
    return {"home": home, "tmp": make_dir(ROOT_USER, now, 0o777)}


def split(path):
    return [p for p in path.split("/") if p]


def join(comps):
    return "/" + "/".join(comps)


def node_size(node):
    """(baytlar, tugunlar soni) — tugun va uning ichidagilari bilan birga."""
    if node["type"] == FILE:
        return len(node["content"].encode("utf-8")), 1
    total_bytes, count = 0, 1
    for child in node["children"].values():
        b, c = node_size(child)
        total_bytes += b
        count += c
    return total_bytes, count


def node_depth(node):
    if node["type"] == FILE or not node["children"]:
        return 0
    return 1 + max(node_depth(c) for c in node["children"].values())


class VirtualFile:
    """Mazmuni boshqa joyda saqlanadigan fayl (masalan, ~/.terminarc)."""

    def read(self):
        raise NotImplementedError

    def write(self, text):
        raise NotImplementedError

    def reset(self):
        raise NotImplementedError


class VFS:
    def __init__(self, tree, username, cwd=None, now=None, virtual=None, limits=Limits):
        self.tree = tree
        self.user = username
        self.home = join(["home", username])
        self.cwd = cwd or self.home
        self.limits = limits
        self.virtual = dict(virtual or {})
        self.dirty = False
        self._now = now or (lambda: int(time.time()))
        self._root = {
            "type": DIR, "mode": 0o755, "owner": ROOT_USER, "mtime": system_fs.SYSTEM_MTIME,
            "children": {**system_fs.get_tree(), **tree},
        }
        self.used_bytes, self.node_count = 0, 0
        for node in tree.values():
            b, c = node_size(node)
            self.used_bytes += b
            self.node_count += c

    # ------------------------------------------------------------------
    # Yo'llar
    # ------------------------------------------------------------------

    def now(self):
        return self._now()

    def abs(self, path):
        """Yo'lni absolyut komponentlar ro'yxatiga aylantiradi."""
        if path == "":
            raise FSError("ENOENT")
        comps = [] if path.startswith("/") else split(self.cwd)
        for part in path.split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                if comps:
                    comps.pop()
            else:
                comps.append(part)
        return comps

    def resolve(self, path):
        return join(self.abs(path))

    def display(self, path):
        """/home/ali/x → ~/x (prompt va xabarlar uchun)."""
        if path == self.home:
            return "~"
        if path.startswith(self.home + "/"):
            return "~" + path[len(self.home):]
        return path

    # ------------------------------------------------------------------
    # O'qish
    # ------------------------------------------------------------------

    def can(self, node, bit):
        mode = node["mode"]
        bits = (mode >> 6) & 7 if node["owner"] == self.user else mode & 7
        return bool(bits & PERM_BITS[bit])

    def _virtual_node(self, path):
        return {
            "type": FILE, "mode": 0o644, "owner": self.user, "mtime": self.now(),
            "content": self.virtual[path].read(), "virtual": True,
        }

    def _walk(self, comps, check=True):
        node = self._root
        for i, name in enumerate(comps):
            if node["type"] != DIR:
                raise FSError("ENOTDIR")
            if check and not self.can(node, "x"):
                raise FSError("EACCES")
            if i == len(comps) - 1:
                path = join(comps)
                if path in self.virtual and not node["children"].get(name):
                    return self._virtual_node(path)
            child = node["children"].get(name)
            if child is None:
                raise FSError("ENOENT")
            node = child
        return node

    def _walk_quiet(self, comps):
        try:
            return self._walk(comps)
        except FSError as exc:
            if exc.code == "ENOENT":
                return None
            raise

    def stat(self, path):
        return self._walk(self.abs(path))

    def exists(self, path):
        try:
            self.stat(path)
            return True
        except FSError:
            return False

    def lookup_raw(self, path):
        """Ruxsatlarni tekshirmasdan tugunni qaytaradi (tekshiruvchi uchun). Yo'q bo'lsa None."""
        try:
            return self._walk(split(path), check=False)
        except FSError:
            return None

    def read_file(self, path):
        node = self.stat(path)
        if node["type"] == DIR:
            raise FSError("EISDIR")
        if not self.can(node, "r"):
            raise FSError("EACCES")
        return node["content"]

    def listdir(self, path):
        """[(nom, tugun), ...] nom bo'yicha tartiblangan."""
        comps = self.abs(path)
        node = self._walk(comps)
        if node["type"] != DIR:
            raise FSError("ENOTDIR")
        if not self.can(node, "r"):
            raise FSError("EACCES")
        items = dict(node["children"])
        prefix = join(comps)
        for vpath in self.virtual:
            parent, _, name = vpath.rpartition("/")
            if (parent or "/") == prefix and name not in items:
                items[name] = self._virtual_node(vpath)
        return sorted(items.items())

    def writable(self, path):
        """nano uchun: bu yo'lga saqlash mumkinmi?"""
        try:
            comps = self.abs(path)
            if join(comps) in self.virtual:
                return True
            node = self._walk_quiet(comps)
            if node is not None:
                return node["type"] == FILE and self.can(node, "w") and self._in_user_layer(comps)
            parent = self._walk(comps[:-1])
            return (
                parent["type"] == DIR and self._in_user_layer(comps[:-1])
                and self.can(parent, "w") and self.can(parent, "x")
            )
        except FSError:
            return False

    def chdir(self, path):
        comps = self.abs(path)
        node = self._walk(comps)
        if node["type"] != DIR:
            raise FSError("ENOTDIR")
        if not self.can(node, "x"):
            raise FSError("EACCES")
        self.cwd = join(comps)

    def ensure_cwd(self):
        """Joriy papka o'chirilgan bo'lsa, uy papkasiga qaytadi."""
        try:
            node = self._walk(split(self.cwd))
            if node["type"] == DIR and self.can(node, "x"):
                return
        except FSError:
            pass
        self.cwd = self.home

    def glob(self, pattern):
        absolute = pattern.startswith("/")
        results = [([] if absolute else split(self.cwd), "/" if absolute else "")]
        for seg in [s for s in pattern.split("/") if s]:
            magic = any(ch in seg for ch in "*?[")
            nxt = []
            for comps, disp in results:
                if magic:
                    try:
                        entries = self.listdir(join(comps))
                    except FSError:
                        continue
                    for name, _ in entries:
                        if name.startswith(".") and not seg.startswith("."):
                            continue
                        if fnmatchcase(name, seg):
                            nxt.append((comps + [name], _join_display(disp, name)))
                else:
                    literal = re.sub(r"\[(.)\]", r"\1", seg)
                    if literal == "..":
                        new = comps[:-1]
                    elif literal == ".":
                        new = comps
                    else:
                        new = comps + [literal]
                    nxt.append((new, _join_display(disp, literal)))
            results = nxt
        found = []
        for comps, disp in results:
            try:
                self._walk(comps)
                found.append(disp)
            except FSError:
                pass
        return sorted(found)

    # ------------------------------------------------------------------
    # Yozish
    # ------------------------------------------------------------------

    def _in_user_layer(self, comps):
        return bool(comps) and comps[0] in self.tree

    def _parent_for_write(self, comps):
        """Ota papkani qaytaradi va unga yozish mumkinligini tekshiradi."""
        if not comps:
            raise FSError("EACCES")
        parent = self._walk(comps[:-1])
        if parent["type"] != DIR:
            raise FSError("ENOTDIR")
        if not self._in_user_layer(comps[:-1]):
            raise FSError("EACCES")
        if not (self.can(parent, "w") and self.can(parent, "x")):
            raise FSError("EACCES")
        return parent

    def _check_name(self, comps, extra_depth=0):
        name = comps[-1]
        if len(name.encode("utf-8")) > self.limits.NAME_BYTES or "\0" in name:
            raise FSError("ENAMETOOLONG")
        if len(comps) + extra_depth > self.limits.DEPTH + 2:
            raise FSError("ENAMETOOLONG")

    def _charge(self, nbytes, nodes):
        if nbytes > 0 and self.used_bytes + nbytes > self.limits.TOTAL_BYTES:
            raise FSError("EDQUOT")
        if nodes > 0 and self.node_count + nodes > self.limits.NODES:
            raise FSError("EDQUOT")
        self.used_bytes += nbytes
        self.node_count += nodes
        self.dirty = True

    def _touch_parent(self, parent):
        parent["mtime"] = self.now()
        self.dirty = True

    def write_file(self, path, content, append=False):
        comps = self.abs(path)
        vpath = join(comps)
        if vpath in self.virtual:
            vfile = self.virtual[vpath]
            vfile.write(vfile.read() + content if append else content)
            return
        if not comps:
            raise FSError("EISDIR")
        parent = self._walk(comps[:-1])
        if parent["type"] != DIR:
            raise FSError("ENOTDIR")
        node = parent["children"].get(comps[-1])
        if node is not None:
            if node["type"] == DIR:
                raise FSError("EISDIR")
            if not self._in_user_layer(comps) or not self.can(node, "w"):
                raise FSError("EACCES")
            new = node["content"] + content if append else content
            new_len = len(new.encode("utf-8"))
            if new_len > self.limits.FILE_BYTES:
                raise FSError("EFBIG")
            self._charge(new_len - len(node["content"].encode("utf-8")), 0)
            node["content"] = new
            node["mtime"] = self.now()
            self.dirty = True
            return
        parent = self._parent_for_write(comps)
        self._check_name(comps)
        size = len(content.encode("utf-8"))
        if size > self.limits.FILE_BYTES:
            raise FSError("EFBIG")
        self._charge(size, 1)
        parent["children"][comps[-1]] = make_file(self.user, self.now(), content)
        self._touch_parent(parent)

    def touch(self, path):
        comps = self.abs(path)
        if join(comps) in self.virtual:
            return
        node = self._walk_quiet(comps)
        if node is None:
            self.write_file(path, "")
            return
        if not self._in_user_layer(comps) or (node["owner"] != self.user and not self.can(node, "w")):
            raise FSError("EACCES")
        node["mtime"] = self.now()
        self.dirty = True

    def _create_dir(self, comps):
        parent = self._parent_for_write(comps)
        self._check_name(comps)
        self._charge(0, 1)
        parent["children"][comps[-1]] = make_dir(self.user, self.now())
        self._touch_parent(parent)

    def mkdir(self, path, parents=False):
        comps = self.abs(path)
        if not comps:
            raise FSError("EEXIST")
        if parents:
            for i in range(1, len(comps) + 1):
                node = self._walk_quiet(comps[:i])
                if node is None:
                    self._create_dir(comps[:i])
                elif node["type"] != DIR:
                    raise FSError("EEXIST" if i == len(comps) else "ENOTDIR")
            return
        if self._walk_quiet(comps) is not None:
            raise FSError("EEXIST")
        self._create_dir(comps)

    def rmdir(self, path):
        comps = self.abs(path)
        node = self._walk(comps)
        if node.get("virtual") or node["type"] != DIR:
            raise FSError("ENOTDIR")
        if node["children"]:
            raise FSError("ENOTEMPTY")
        parent = self._parent_for_write(comps)
        del parent["children"][comps[-1]]
        self._charge(0, -1)
        self._touch_parent(parent)

    def _check_removable(self, node):
        if node["type"] != DIR:
            return
        if node["children"] and not (self.can(node, "r") and self.can(node, "w") and self.can(node, "x")):
            raise FSError("EACCES")
        for child in node["children"].values():
            self._check_removable(child)

    def remove(self, path, recursive=False):
        comps = self.abs(path)
        vpath = join(comps)
        node = self._walk(comps)
        if node.get("virtual"):
            self.virtual[vpath].reset()
            return
        if node["type"] == DIR:
            if not recursive:
                raise FSError("EISDIR")
            if vpath == self.home:
                # Haqiqiy Linux'dagidek: ichidagilar o'chadi, uy papkasining o'zi qoladi
                for name in list(node["children"]):
                    self.remove(join(comps + [name]), recursive=True)
                raise FSError("EACCES")
            self._check_removable(node)
        parent = self._parent_for_write(comps)
        size, count = node_size(node)
        del parent["children"][comps[-1]]
        self._charge(-size, -count)
        self._touch_parent(parent)

    def _clone(self, node):
        if node["type"] == FILE:
            if not self.can(node, "r"):
                raise FSError("EACCES")
            return make_file(self.user, self.now(), node["content"], node["mode"] & 0o777)
        if not (self.can(node, "r") and self.can(node, "x")):
            raise FSError("EACCES")
        clone = make_dir(self.user, self.now(), node["mode"] & 0o777)
        for name, child in node["children"].items():
            clone["children"][name] = self._clone(child)
        return clone

    def _target(self, src_comps, dst):
        """cp/mv uchun: manzil papka bo'lsa, uning ichiga manba nomi bilan."""
        t_comps = self.abs(dst)
        t_node = self._walk_quiet(t_comps)
        if t_node is not None and t_node["type"] == DIR and src_comps:
            t_comps = t_comps + [src_comps[-1]]
            t_node = self._walk_quiet(t_comps)
        return t_comps, t_node

    def copy(self, src, dst, recursive=False):
        s_comps = self.abs(src)
        s_node = self._walk(s_comps)
        if s_node["type"] == DIR and not recursive:
            raise FSError("EISDIR")
        t_comps, t_node = self._target(s_comps, dst)
        if t_comps == s_comps:
            raise FSError("EINVAL", "source and destination are the same file")
        if s_node["type"] == DIR and t_comps[:len(s_comps)] == s_comps:
            raise FSError("EINVAL", "cannot copy a directory into itself")
        if t_node is not None:
            if t_node["type"] == DIR and not t_node.get("virtual"):
                if s_node["type"] != DIR:
                    raise FSError("EISDIR")
                for name in sorted(s_node["children"]):
                    self.copy(join(s_comps + [name]), join(t_comps), recursive=True)
                return join(t_comps)
            if s_node["type"] == DIR:
                raise FSError("ENOTDIR", "cannot overwrite non-directory with directory")
            self.write_file(join(t_comps), self._clone(s_node)["content"])
            return join(t_comps)
        clone = self._clone(s_node)
        if clone["type"] == FILE:
            self.write_file(join(t_comps), clone["content"])
            created = self._walk(t_comps)
            created["mode"] = clone["mode"]
            return join(t_comps)
        parent = self._parent_for_write(t_comps)
        self._check_name(t_comps, node_depth(clone))
        size, count = node_size(clone)
        self._charge(size, count)
        parent["children"][t_comps[-1]] = clone
        self._touch_parent(parent)
        return join(t_comps)

    def move(self, src, dst):
        s_comps = self.abs(src)
        if not s_comps:
            raise FSError("EACCES")
        s_node = self._walk(s_comps)
        t_comps, t_node = self._target(s_comps, dst)
        if t_comps == s_comps:
            raise FSError("EINVAL", "source and destination are the same file")
        if s_node["type"] == DIR and t_comps[:len(s_comps)] == s_comps:
            raise FSError("EINVAL", "cannot move a directory to a subdirectory of itself")
        if s_node.get("virtual"):
            self.write_file(join(t_comps), s_node["content"])
            self.virtual[join(s_comps)].reset()
            return join(t_comps)
        if join(t_comps) in self.virtual:
            if s_node["type"] == DIR:
                raise FSError("EISDIR")
            self.virtual[join(t_comps)].write(s_node["content"])
            self.remove(join(s_comps))
            return join(t_comps)
        s_parent = self._parent_for_write(s_comps)
        t_parent = self._parent_for_write(t_comps)
        self._check_name(t_comps, node_depth(s_node))
        if t_node is not None:
            if t_node["type"] == DIR:
                if s_node["type"] != DIR:
                    raise FSError("EISDIR")
                if t_node["children"]:
                    raise FSError("ENOTEMPTY")
            elif s_node["type"] == DIR:
                raise FSError("ENOTDIR", "cannot overwrite non-directory with directory")
            size, count = node_size(t_node)
            self._charge(-size, -count)
        del s_parent["children"][s_comps[-1]]
        t_parent["children"][t_comps[-1]] = s_node
        self._touch_parent(s_parent)
        self._touch_parent(t_parent)
        return join(t_comps)

    def chmod(self, path, mode_fn, recursive=False):
        node = self.stat(path)
        if node.get("virtual"):
            return
        self._chmod_node(node, mode_fn, recursive)

    def _chmod_node(self, node, mode_fn, recursive):
        if node["owner"] != self.user:
            raise FSError("EPERM")
        node["mode"] = mode_fn(node["mode"], node["type"] == DIR) & 0o777
        self.dirty = True
        if recursive and node["type"] == DIR:
            for child in node["children"].values():
                self._chmod_node(child, mode_fn, recursive)


def _join_display(disp, name):
    if disp == "":
        return name
    if disp.endswith("/"):
        return disp + name
    return disp + "/" + name
