"""A pod without a public IP / TCP 22 (RunPod Community): files through its Jupyter (contents API), commands
through the ssh.runpod.io proxy (TTY, commands on stdin). Used by pod.py (JupyterPod) and repaint/pod_paint.py.

Set from the pod's Connect tab (never printed):
    POD_JUPYTER        https://<pod id>-8888.proxy.runpod.net
    POD_JUPYTER_TOKEN  the token in Jupyter Lab's link (?token=...)
    POD_PROXY          <pod id>-<n>@ssh.runpod.io
    POD_KEY            the ssh key (default: the main repo's ppp)

Jupyter refuses hidden paths (.cache): uploads go to /workspace/_up/ and are moved with a command.
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import tarfile
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

KEY = os.environ.get("POD_KEY", r"C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private\ppp")
CHUNK = 16 * 1024 * 1024
UA = {"User-Agent": "curl/8.0"}      # the proxy refuses Python's default agent (403)


def _env(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        raise SystemExit(f"{name} is not set (see gpu_box/jupyter_link.py)")
    return v


def enabled() -> bool:
    return bool(os.environ.get("POD_JUPYTER"))


def _api(method: str, path: str, body: dict | None = None) -> bytes:
    url, tok = _env("POD_JUPYTER").rstrip("/"), _env("POD_JUPYTER_TOKEN")
    req = urllib.request.Request(f"{url}/api/contents/{path.lstrip('/')}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "Authorization": "token " + tok, **UA})
    with urllib.request.urlopen(req, timeout=600) as r:
        return r.read()


def upload_file(local: Path, remote: str) -> None:
    """One file to an absolute, visible path on the pod (parent directory must exist)."""
    data = Path(local).read_bytes()
    parts = [data[i:i + CHUNK] for i in range(0, len(data), CHUNK)] or [b""]
    for n, part in enumerate(parts, 1):
        body = {"type": "file", "format": "base64", "name": Path(remote).name, "path": remote.lstrip("/"),
                "content": base64.b64encode(part).decode()}
        if len(parts) > 1:
            body["chunk"] = -1 if n == len(parts) else n
        _api("PUT", remote, body)


def download_file(remote: str, local: Path) -> bool:
    """False if the file is not there (404)."""
    url, tok = _env("POD_JUPYTER").rstrip("/"), _env("POD_JUPYTER_TOKEN")
    req = urllib.request.Request(f"{url}/files/{remote.lstrip('/')}", headers={"Authorization": "token " + tok, **UA})
    try:
        with urllib.request.urlopen(req, timeout=3600) as r, open(local, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        return True
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        raise


def run(cmd: str, timeout: float = 600) -> tuple[str, int]:
    """A command on the pod through the proxy; returns (output, exit code). The markers are split in the sent
    text so the echoed command never matches them."""
    src = ("stty -echo 2>/dev/null; echo __BE''GIN__\n" + cmd.replace("\r", "") +
           "\necho __R''C__$?; echo __E''ND__; exit\n")
    for attempt in range(3):
        p = subprocess.run(["ssh", "-tt", "-i", KEY, "-o", "StrictHostKeyChecking=accept-new",
                            "-o", "ConnectTimeout=25", _env("POD_PROXY")],
                           input=src.encode(), capture_output=True, timeout=timeout)
        out = p.stdout.decode("utf-8", "replace").replace("\r", "")
        if "__BEGIN__\n" in out and "__END__" in out:
            body = out.split("__BEGIN__\n", 1)[1].split("__END__")[0]
            # the proxy's terminal adds prompt and title escapes ("ESC]0;root@...", "ESC[?2004h"): drop them, and
            # the lines they leave empty, so callers can compare output ("yes") and list files from it
            body = re.sub(r"\x1b\][^\x07]*\x07|\x1b\[[0-9;?]*[A-Za-z]", "", body)
            body = re.sub(r"(?m)^root@[^\n]*[#$] ?$", "", body)
            body = "\n".join(l for l in body.split("\n") if l.strip()) + "\n"
            rc = 0
            if "__RC__" in body:
                body, tail = body.rsplit("__RC__", 1)
                rc = int(tail.strip() or 0)
            return body, rc
        time.sleep(5 * (attempt + 1))        # the proxy dropped the session: try again
    raise SystemExit(f"the pod proxy gave no answer for: {cmd[:200]}")


def mkdir(remote: str) -> None:
    out, rc = run(f"mkdir -p {remote}")
    if rc:
        raise SystemExit(f"mkdir {remote} failed: {out[-300:]}")


def put(local: Path, remote: str) -> None:
    """Like `scp -r local root@pod:remote` when remote does not exist yet: a file lands at remote, a folder's
    contents land in remote."""
    tag = uuid.uuid4().hex[:8]
    run("mkdir -p /workspace/_up")
    if Path(local).is_dir():
        with tempfile.TemporaryDirectory() as t:
            tar = Path(t) / "up.tar"
            with tarfile.open(tar, "w", dereference=True) as tf:
                tf.add(local, arcname=".")
            upload_file(tar, f"/workspace/_up/{tag}.tar")
        out, rc = run(f"mkdir -p {remote} && tar -xf /workspace/_up/{tag}.tar -C {remote} --no-same-owner "
                      f"&& rm /workspace/_up/{tag}.tar")
    else:
        upload_file(local, f"/workspace/_up/{tag}")
        out, rc = run(f"mkdir -p $(dirname {remote}) && mv /workspace/_up/{tag} {remote}")
    if rc:
        raise SystemExit(f"put {local} -> {remote} failed: {out[-500:]}")


def get(remote: str, local_dir: Path) -> None:
    """Like `scp -r root@pod:remote local_dir`: remote (file or folder) lands inside local_dir."""
    tag = uuid.uuid4().hex[:8]
    out, rc = run(f"mkdir -p /workspace/_up && tar -cf /workspace/_up/{tag}.tar -C $(dirname {remote}) "
                  f"$(basename {remote})")
    if rc:
        raise SystemExit(f"get {remote} failed: {out[-500:]}")
    Path(local_dir).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        tar = Path(t) / "dl.tar"
        if not download_file(f"/workspace/_up/{tag}.tar", tar):
            raise SystemExit(f"get {remote}: the tar did not arrive")
        with tarfile.open(tar) as tf:
            tf.extractall(local_dir)
    run(f"rm -f /workspace/_up/{tag}.tar")
