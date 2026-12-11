"""Tizim qatlami: /etc va /var.

Bu daraxt kodda turadi, hamma foydalanuvchilar uchun bitta nusxa bo'ladi va
bazaga yozilmaydi. Egasi `root`, shuning uchun foydalanuvchi uni faqat o'qiy oladi.
Hech qachon o'zgartirilmasligi kerak: VFS barcha yozish amallarida buni tekshiradi.
"""

import functools

SYSTEM_MTIME = 1767225600  # 2026-01-01 00:00 UTC
HOSTNAME = "termina"


def _file(content, mode=0o644):
    return {"type": "file", "mode": mode, "owner": "root", "mtime": SYSTEM_MTIME, "content": content}


def _dir(children, mode=0o755):
    return {"type": "dir", "mode": mode, "owner": "root", "mtime": SYSTEM_MTIME, "children": children}


OS_RELEASE = """PRETTY_NAME="Termina Linux 2.0"
NAME="Termina Linux"
VERSION_ID="2.0"
VERSION="2.0 (O'quv muhiti)"
ID=termina
HOME_URL="https://termina.uz"
"""

PASSWD = """root:x:0:0:root:/root:/bin/bash
daemon:x:1:1:daemon:/usr/sbin:/usr/sbin/nologin
www-data:x:33:33:www-data:/var/www:/usr/sbin/nologin
postgres:x:105:110:PostgreSQL administrator:/var/lib/postgresql:/bin/bash
student:x:1000:1000:Termina foydalanuvchisi:/home/student:/bin/bash
"""

MOTD = """Termina Linux 2.0 ga xush kelibsiz!

Bu xavfsiz o'quv muhiti: bu yerda hech narsani buzib qo'yolmaysiz.
Yordam: help   Buyruq haqida: man <buyruq>   Topshiriq: task new
"""


def _syslog():
    services = [
        ("systemd[1]", "INFO", "Started Daily apt download activities."),
        ("sshd[812]", "INFO", "Accepted publickey for deploy from 10.0.0.15 port 52144"),
        ("CRON[1021]", "INFO", "(root) CMD (cd / && run-parts --report /etc/cron.hourly)"),
        ("kernel", "WARNING", "TCP: request_sock_TCP: Possible SYN flooding on port 443."),
        ("nginx[640]", "INFO", "worker process 645 started"),
        ("postgres[702]", "ERROR", "could not connect to server: Connection refused"),
        ("sshd[1290]", "WARNING", "Failed password for invalid user admin from 185.220.101.4 port 40112"),
        ("systemd[1]", "INFO", "Starting Cleanup of Temporary Directories..."),
        ("app[2201]", "ERROR", "disk usage at 91% on /dev/sda1"),
        ("CRON[1450]", "INFO", "(www-data) CMD (php /var/www/cron.php)"),
        ("kernel", "INFO", "eth0: link up, 1000Mbps, full-duplex"),
        ("app[2201]", "ERROR", "Timeout while waiting for database response"),
    ]
    lines = []
    for i in range(48):
        name, level, text = services[(i * 7) % len(services)]
        hour, minute, second = 8 + i // 12, (i * 5) % 60, (i * 13) % 60
        lines.append(f"Jan 10 {hour:02d}:{minute:02d}:{second:02d} termina {name}: {level}: {text}")
    return "\n".join(lines) + "\n"


def _access_log():
    ips = ["192.168.1.10", "10.0.0.15", "185.220.101.4", "192.168.1.22", "10.0.0.7"]
    paths = [
        ("GET", "/", 200), ("GET", "/api/tasks", 200), ("POST", "/api/login", 401),
        ("GET", "/static/app.js", 304), ("GET", "/admin", 403), ("GET", "/favicon.ico", 404),
        ("POST", "/api/terminal", 200), ("GET", "/api/profile", 500),
    ]
    lines = []
    for i in range(40):
        ip = ips[(i * 3) % len(ips)]
        method, path, status = paths[(i * 5) % len(paths)]
        size = 120 + (i * 97) % 4000
        lines.append(
            f'{ip} - - [10/Jan/2026:{9 + i // 10:02d}:{(i * 7) % 60:02d}:{(i * 11) % 60:02d} +0500] '
            f'"{method} {path} HTTP/1.1" {status} {size} "-" "Mozilla/5.0"'
        )
    return "\n".join(lines) + "\n"


@functools.cache
def get_tree():
    """Tizim qatlamining yuqori darajadagi papkalari: {"etc": ..., "var": ...}."""
    return {
        "etc": _dir({
            "hostname": _file(HOSTNAME + "\n"),
            "os-release": _file(OS_RELEASE),
            "passwd": _file(PASSWD),
            "motd": _file(MOTD),
            "shadow": _file("root:*:19000:0:99999:7:::\n", mode=0o640),
        }),
        "var": _dir({
            "log": _dir({
                "syslog": _file(_syslog()),
                "nginx": _dir({"access.log": _file(_access_log())}),
            }),
        }),
    }
