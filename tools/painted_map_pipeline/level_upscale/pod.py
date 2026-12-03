r"""This PC <-> the RunPod pod, through RunPod's SSH proxy only (no public IP; needs a TTY; files go as base64).
Needs env POD (from RunPod's Connect "SSH" line, e.g. abc123-64410f2e@ssh.runpod.io) and POD_KEY (the key RunPod
has: C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private\ppp; not ~/.ssh/id_ed25519).

    python -X utf8 -I pod.py run "<shell command>"      prints the command's output
    python -X utf8 -I pod.py put <local file> <pod path>   2 MB pieces, 8 at a time, md5 checked
    python -X utf8 -I pod.py get <pod path> <local file>   2 MB pieces, 8 at a time, md5 checked
    python -X utf8 -I pod.py secret <pod path>             the clipboard to a pod file (chmod 600); prints lengths only
Speed through the proxy: roughly 6-10 MB a minute. Git Bash: prefix with MSYS_NO_PATHCONV=1."""
import base64, hashlib, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

CH = 2 * 1024 * 1024


def ssh(script, timeout=1800):
    p = subprocess.run(["ssh", "-tt", "-i", os.environ["POD_KEY"], "-o", "StrictHostKeyChecking=accept-new", os.environ["POD"]],
                       input=("stty -echo\n" + script + "\nexit\n").encode(), capture_output=True, timeout=timeout)
    return p.stdout.decode("utf-8", "replace").replace("\r", "")


def run(cmd):
    o = ssh('echo @@""BEG\n' + cmd + '\necho @@""END')   # newlines, not ";": a command may end in "&"
    m = re.search(r"@@BEG\n(.*)@@END", o, re.S)
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", m.group(1) if m else o)


def put(local, remote):
    data = open(local, "rb").read()
    parts = [data[i:i + CH] for i in range(0, len(data), CH)] or [b""]
    q = "'" + remote + "'"

    def one(k):
        b = base64.b64encode(parts[k]).decode()
        for _ in range(3):
            o = ssh(f"mkdir -p \"$(dirname {q})\"; base64 -d > {q}.part{k:04d} <<'B64'\n" + "\n".join(b[j:j + 76] for j in range(0, len(b), 76))
                    + f"\nB64\necho SZ$(stat -c %s {q}.part{k:04d})ZZ")
            if re.findall(r"SZ(\d+)ZZ", o)[-1:] == [str(len(parts[k]))]:
                return
        raise SystemExit(f"FAILED piece {k} of {local}")
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(one, range(len(parts))))
    o = ssh(f"cat {q}.part* > {q} && rm {q}.part* && echo MD$(md5sum {q} | cut -c1-32)ZZ")
    ok = re.findall(r"MD([0-9a-f]{32})ZZ", o)[-1:] == [hashlib.md5(data).hexdigest()]
    print("PUT" if ok else "MISMATCH", local, len(data))
    if not ok:
        raise SystemExit(1)


def get(remote, local):
    q = "'" + remote + "'"
    o = ssh(f"echo SZ$(stat -c %s {q})ZZ MD$(md5sum {q} | cut -c1-32)ZZ")
    size, md5 = int(re.findall(r"SZ(\d+)ZZ", o)[-1]), re.findall(r"MD([0-9a-f]{32})ZZ", o)[-1]

    def one(k):
        for _ in range(3):
            o = ssh(f'echo @@""BEG; dd if={q} bs={CH} skip={k} count=1 2>/dev/null | base64 -w0; echo; echo @@""END')
            m = re.search(r"@@BEG\n([A-Za-z0-9+/=]*)\n@@END", o)
            if m:
                return base64.b64decode(m.group(1))
        raise SystemExit(f"FAILED piece {k} of {remote}")
    with ThreadPoolExecutor(8) as ex:
        data = b"".join(ex.map(one, range((size + CH - 1) // CH)))
    ok = len(data) == size and hashlib.md5(data).hexdigest() == md5
    os.makedirs(os.path.dirname(os.path.abspath(local)), exist_ok=True)
    open(local, "wb").write(data)
    print("GOT" if ok else "MISMATCH", local, len(data))
    if not ok:
        raise SystemExit(1)


def secret(remote):
    v = subprocess.run(["powershell", "-NoProfile", "-c", "Get-Clipboard"], capture_output=True, text=True).stdout.strip()
    b = base64.b64encode(v.encode()).decode()
    o = ssh(f"umask 077; echo {b} | base64 -d > {remote}; echo LEN$(wc -c < {remote})ZZ")
    m = re.findall(r"LEN(\d+)ZZ", o)
    print("clipboard", len(v), "pod", m[-1] if m else "?")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "run":
        sys.stdout.write(run(a[1]))
    elif a[0] == "secret":
        secret(a[1])
    else:
        {"put": put, "get": get}[a[0]](a[1], a[2])
