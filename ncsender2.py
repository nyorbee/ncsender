#!/usr/bin/env python3
"""
Nextcloud SFTP Uploader v34 (built on v33)
Changes from v33:
- Second way of sending: HTTPS, through the normal Nextcloud address, for use outside the home
  network (no SSH and no sudo needed, only NC User + NC app password). Big files go in chunks;
  if the connection is dropped while the server joins them (Cloudflare: after 100 s), the
  program waits for the server instead of sending everything again, and then reads pieces of
  the finished file back to make sure it is complete. Interrupted uploads can be continued.
- Nextcloud URL and NC app password moved from SHARE LINK to NEXTCLOUD (both ways use them)
- Website link under the logo
- Progress and messages also work with Tk 9 (newer Python versions)
- Share links window scales with the display scaling (columns and buttons were cut off at 150-200 %)
Changes in v33 (from v32):
- SSH host key verification is back (it was in v18 and got lost): the first connection to a
  server asks you to confirm its fingerprint and remembers it
  (~/.nextcloud_sftp_uploader_known_hosts); if the key of a known server ever changes, the
  connection is stopped with a warning BEFORE any password is sent
Changes in v32 (from v31):
- Share links window: the "Expires" column is wide enough for the whole date
- The window size is remembered (when you resize it and close the program)
Changes in v31 (from v30):
- "Browse..." next to Target folder: pick the destination from a list of your Nextcloud folders
- Share links window: "Edit link" (change token, password, expiry, label of an existing link)
  and "Share file/folder" (create a link for something already on the server)
Changes in v30 (from v29):
- "Browse share links" window: new "Delete link" button (multi-select, asks for confirmation)
Changes in v29 (from v28):
- New button "Browse share links": lists ALL existing public links of the NC user (also ones
  created in the browser), with filter, sorting and Copy link (double-click copies too)
Changes in v28 (from v27):
- Logo hover: no overlay/outline any more - the half under the mouse is simply brightened
Changes in v27 (from v26):
- "Created by IT Guy" logo is split in half: left half -> Facebook, right half -> GitHub;
  the half under the mouse is highlighted
Changes in v26 (from v25):
- Custom token flow: checks the token is free, sets it, reads it back from the server and
  tests the link. If anything fails, a dialog explains why and asks for another token,
  which is tested the same way (repeat until it works or you keep the random link)
Changes in v25 (from v24):
- Custom token is verified: the real token/URL is read back from the server and the link
  is opened once to check it works; if it does not, the program reverts to the original
  random token (a working link is always returned) and says why
Changes in v24 (from v23):
- Share API requests send a browser-like User-Agent (Cloudflare error 1010 blocked the
  default "Python-urllib" signature with HTTP 403)
Changes in v23 (from v22):
- Share link errors now show the server's real message (HTTP 403 etc.) + a hint
- "Try again" re-reads the form (link password, days, label, token, URL, app password),
  so you can fix a field and retry without re-uploading
- Small dialogs get the program icon
Changes in v22 (from v21):
- Share link failures: "Try again" dialog + "Retry share link" button (retries only failed items)
- SSL: tries the system certificate store first, then the certifi bundle automatically;
  if still failing, the dialog offers a one-time "Try again (ignore SSL check)"
Changes in v21 (from v20):
- Only the Nextcloud URL and the NC app password are remembered for the share link;
  link password, expiry, label and the on/off checkbox are no longer saved
Changes in v20 (from v19):
- "Create public share link" is ticked by default and its fields are visible at start
- Link password is remembered in the system keyring (token is never remembered)
Changes in v19 (from v17):
- Optional public share link created right after upload (Nextcloud OCS Share API):
  custom token (needs admin option), link password, expiry in days, label.
  Link is copied to the clipboard and shown in a dialog with Copy buttons.
- NC app password stored in the system keyring (like the other passwords)
- Fixed: "SSH / SFTP" section title was hidden under "NEXTCLOUD"
Changes in v17 (from v16):
- New field "Server temp dir" (default /tmp) - choose a folder with enough free space
- Pre-flight check: free space on the server temp dir vs. total upload size
- On upload failure: shows how far it got + free space on server; writes ~/NCSender_upload.log
- "Clean tmp" uses the selected temp dir
Changes in v16 (from v15):
- Drag & drop failure now reports the real underlying Tcl error and writes
  ~/NCSender_dnd.log (traceback + list of files found in the tkdnd folder)
Changes in v15 (from v14):
- Window stays hidden until fully built and sized (no small window flashing/resizing at start)
Changes in v14 (from v13):
- Fixes the stray empty "tk" window left over when drag & drop failed to load
- Shows the reason in the status bar when drag & drop is unavailable
Changes in v13 (from v12, fixes for compiled .exe):
- Never runs pip when frozen/compiled (sys.executable is the exe itself -> would relaunch it)
- Drag & drop falls back to plain Tk if tkdnd cannot be loaded
- Startup crashes are shown in a message box and saved to ~/NCSender_error.log
- keyring: explicitly selects the Windows Credential Manager backend
Changes in v12 (from v11):
- Drag & drop files/folders onto the window to add them to the send list (tkinterdnd2)
- Dropped/picked items accumulate; new "Clear" button empties the list
Changes in v11 (from v10):
- Passwords (SSH password, key passphrase, sudo password) are stored in the system
  keyring (Windows Credential Manager / macOS Keychain / Secret Service) instead of
  the JSON file. The JSON keeps only non-sensitive settings.
- Automatic migration of old plaintext passwords from the JSON file into the keyring
- "Forget saved passwords" button
- If no keyring backend is available, passwords are NOT saved (never falls back to plaintext)
- Sudo plaintext warning dialog removed (replaced by a short note)
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import os, sys, json, time, socket, secrets, io, re, base64, hashlib, queue

CONFIG_FILE = os.path.join(os.path.expanduser("~"), ".nextcloud_sftp_uploader.json")
KR_SERVICE  = "NextcloudSFTPUploader"

BG      = "#0f1117"
BG2     = "#1a1d27"
BG3     = "#22263a"
ACCENT  = "#4f8ef7"
ACCENT2 = "#7c3aed"
SUCCESS = "#22c55e"
WARNING = "#f59e0b"
ERROR   = "#ef4444"
FG      = "#e2e8f0"
FG2     = "#94a3b8"
FONT    = ("Consolas", 10)
FONT_SM = ("Consolas", 9)
FONT_LG = ("Consolas", 12, "bold")
FONT_XL = ("Consolas", 15, "bold")


def load_config():
    try:
        with open(CONFIG_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(data):
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(data, f, indent=2)
        try:
            os.chmod(CONFIG_FILE, 0o600)
        except Exception:
            pass
    except Exception:
        pass


def is_frozen():
    return getattr(sys, "frozen", False) or "__compiled__" in globals()


def install_if_missing(pkg):
    try:
        __import__(pkg)
    except ImportError:
        if is_frozen():
            raise            # inside an exe: never try to pip install
        import subprocess
        subprocess.check_call([sys.executable, "-m", "pip", "install", pkg, "-q"])


# ── Drag & drop support (optional – falls back to plain Tk if unavailable) ───
try:
    install_if_missing("tkinterdnd2")
    from tkinterdnd2 import TkinterDnD, DND_FILES
    _TkBase = TkinterDnD.Tk
    DND_OK  = True
except Exception:
    _TkBase = tk.Tk
    DND_OK  = False
DND_ERR = ""


# ── Keyring helpers ──────────────────────────────────────────────────────────

def kr_available():
    try:
        import keyring
        if sys.platform == "win32":
            try:
                from keyring.backends.Windows import WinVaultKeyring
                keyring.set_keyring(WinVaultKeyring())
            except Exception:
                pass
        be = keyring.get_keyring()
        if be.__class__.__module__.startswith("keyring.backends.fail"):
            return False
        return getattr(be, "priority", 1) > 0
    except Exception:
        return False


def kr_get(name):
    try:
        import keyring
        return keyring.get_password(KR_SERVICE, name) or ""
    except Exception:
        return ""


def kr_set(name, value):
    try:
        import keyring
        keyring.set_password(KR_SERVICE, name, value)
        return True
    except Exception:
        return False


def kr_delete(name):
    try:
        import keyring
        keyring.delete_password(KR_SERVICE, name)
    except Exception:
        pass


FACEBOOK_URL = "https://www.facebook.com/ajtiguy"
GITHUB_URL   = "https://github.com/nyorbee"
WEBSITE_URL  = "https://itguy.com.pl"

LOG_FILE = os.path.join(os.path.expanduser("~"), "NCSender_upload.log")
KNOWN_HOSTS_FILE = os.path.join(os.path.expanduser("~"), ".nextcloud_sftp_uploader_known_hosts")


def log_line(msg):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}\n")
    except Exception:
        pass


def human_size(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


def q(s):
    """Shell single-quote escape."""
    return s.replace("'", "'\\''")


def hostkey_name(host, port):
    """Name under which a server is stored in the known-hosts file (OpenSSH convention)."""
    return host if int(port) == 22 else f"[{host}]:{port}"


def host_fingerprint(key):
    """SHA256 fingerprint of a host key, in the same format as `ssh-keygen -lf`."""
    digest = hashlib.sha256(key.asbytes()).digest()
    return "SHA256:" + base64.b64encode(digest).decode().rstrip("=")


def default_key_path():
    ssh_dir = os.path.join(os.path.expanduser("~"), ".ssh")
    for name in ("id_ed25519", "id_rsa", "id_ecdsa"):
        p = os.path.join(ssh_dir, name)
        if os.path.isfile(p):
            return p
    return ""


class SSLVerifyError(Exception):
    pass


# ── HTTPS upload (through Nextcloud itself, works from anywhere) ─────────────
#
# Used outside the home network, where SSH is not reachable. Big files go up in chunks, then the
# server joins them. Joining a few GB takes minutes, and a proxy (Cloudflare: 100 s) may drop the
# connection meanwhile although the server carries on. So after a dropped connection this code
#   - never sends the file again and never touches the chunks,
#   - keeps asking the server whether it is done,
#   - and only reports success after reading pieces of the finished file back and comparing them.

HTTPS_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 NCSenderz/1.0")
RESUME_FILE = os.path.join(os.path.expanduser("~"), ".nextcloud_sftp_uploader_resume.json")


class UploadCancelled(Exception):
    pass


class HttpFail(Exception):
    """HTTP error. from_nextcloud: Nextcloud itself answered (not a proxy in between)."""
    def __init__(self, code, msg="", from_nextcloud=False):
        self.code, self.msg, self.from_nextcloud = code, msg, from_nextcloud
        super().__init__(f"HTTP {code}" + (f": {msg}" if msg else ""))


class NetFail(Exception):
    """No answer: connection dropped, timed out or could not be made."""


class _FilePart:
    """Reads one part of a local file for an HTTP request body, reporting progress."""
    def __init__(self, fh, offset, length, on_read, cancelled):
        self.fh, self.left, self.on_read, self.cancelled = fh, length, on_read, cancelled
        fh.seek(offset)

    def read(self, n=-1):
        if self.cancelled():
            raise UploadCancelled()
        want = self.left if n is None or n < 0 else min(max(n, 262144), self.left)
        if want <= 0:
            return b""
        data = self.fh.read(want)
        if not data:
            raise FileChanged("the file got shorter while it was being sent")
        self.left -= len(data)
        self.on_read(len(data))
        return data


class FileChanged(Exception):
    pass


class HttpsSender:
    CHUNK       = 50 * 1024 * 1024        # Cloudflare (free plan) refuses requests over 100 MB
    MAX_CHUNK   = 95 * 1024 * 1024
    MAX_CHUNKS  = 10000                   # Nextcloud's limit
    TRIES       = 8                       # per chunk
    POLL_EVERY  = 5                       # s between "is it joined yet?"
    MOVE_TIMEOUT = 180                    # s to wait for the answer itself, then just keep asking
    SAMPLE      = 65536

    def __init__(self, url, user, app_pw, ssl_ctx, cancel_flag, on_progress, on_status, log):
        import urllib.parse
        self.quote   = urllib.parse.quote
        self.base    = url.rstrip("/")
        self.user    = user
        self.auth    = "Basic " + base64.b64encode(f"{user}:{app_pw}".encode()).decode()
        self.ssl_ctx = ssl_ctx            # function(mode) -> SSLContext
        self.cancel  = cancel_flag
        self.progress, self.status, self.log = on_progress, on_status, log
        self.ctx     = None
        self.made    = set()              # folders known to exist

    # ── HTTP ──

    def _check_cancel(self):
        if self.cancel.is_set():
            raise UploadCancelled()

    def _sleep(self, s):
        if self.cancel.wait(s):
            raise UploadCancelled()

    def _req(self, method, url, body=None, length=None, headers=None, timeout=60, limit=None):
        """Returns (status, headers, data). Raises HttpFail / NetFail / SSLVerifyError."""
        import urllib.request, urllib.error, http.client, ssl
        req = urllib.request.Request(url, data=body, method=method)
        req.add_header("Authorization", self.auth)
        req.add_header("User-Agent", HTTPS_UA)
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        if length is not None:
            req.add_header("Content-Length", str(length))
            req.add_header("Content-Type", "application/octet-stream")
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=self.ctx) as r:
                return r.status, r.headers, r.read(limit) if limit else r.read()
        except urllib.error.HTTPError as e:
            try:
                raw = e.read(65536) or b""
            except Exception:
                raw = b""
            txt = raw.decode("utf-8", errors="replace")
            m   = re.search(r"<s:message>(.*?)</s:message>", txt, re.S)
            nc  = "sabredav.org" in txt
            msg = (m.group(1) if m else re.sub(r"<(style|script).*?</\1>|<[^>]+>", " ", txt, flags=re.S))
            msg = re.sub(r"\s+", " ", msg).strip()[:200]
            self.log(f"HTTPS {method} {self._short(url)} -> HTTP {e.code} {msg}")
            raise HttpFail(e.code, msg, nc)
        except (UploadCancelled, FileChanged):
            raise
        except (OSError, http.client.HTTPException) as e:      # URLError and timeouts are OSError
            reason = getattr(e, "reason", e)
            if isinstance(reason, ssl.SSLCertVerificationError):
                raise SSLVerifyError(str(reason))
            self.log(f"HTTPS {method} {self._short(url)} -> no answer: {reason!r}")
            raise NetFail(str(reason) or type(reason).__name__)

    def _short(self, url):
        return url[len(self.base):]

    @staticmethod
    def _transient(e):
        return isinstance(e, NetFail) or (isinstance(e, HttpFail) and
                (e.code in (408, 425, 429) or (e.code >= 500 and e.code not in (501, 507))))

    def _req_retry(self, *a, **k):
        for n in range(self.TRIES):
            self._check_cancel()
            try:
                return self._req(*a, **k)
            except (NetFail, HttpFail) as e:
                if not self._transient(e) or n == self.TRIES - 1:
                    raise
                self._sleep(min(2 ** n, 30))

    def _files_url(self, rel):
        return f"{self.base}/remote.php/dav/files/{self.quote(self.user)}/" + self.quote(rel.strip("/"))

    def _session_url(self, sid):
        return f"{self.base}/remote.php/dav/uploads/{self.quote(self.user)}/{sid}"

    def _propfind(self, url, depth, props):
        import xml.etree.ElementTree as ET
        import urllib.parse
        body = ('<?xml version="1.0"?><d:propfind xmlns:d="DAV:"><d:prop>' +
                "".join(f"<d:{p}/>" for p in props) + "</d:prop></d:propfind>").encode()
        try:
            _, _, raw = self._req_retry("PROPFIND", url, body,
                                        headers={"Depth": str(depth), "Content-Type": "application/xml"})
        except HttpFail as e:
            if e.code == 404:
                return None
            raise
        ns, out = {"d": "DAV:"}, []
        for resp in ET.fromstring(raw).findall("d:response", ns):
            row = {p: resp.findtext(f".//d:{p}", "", ns) for p in props}
            row["name"] = urllib.parse.unquote(resp.findtext("d:href", "", ns)).rstrip("/").rsplit("/", 1)[-1]
            out.append(row)
        return out

    # ── Public steps ──

    def connect(self):
        """Checks the address, certificate and login. Returns free quota in bytes or None."""
        last = None
        for mode in ("default", "certifi"):
            try:
                self.ctx = self.ssl_ctx(mode)
            except Exception:
                continue                              # certifi not installed
            try:
                rows = self._propfind(self._files_url(""), 0, ["quota-available-bytes"])
            except SSLVerifyError as e:
                last = e
                continue
            except HttpFail as e:
                if e.code == 401:
                    raise Exception("Nextcloud rejected the login. Check NC User and the NC app "
                                    "password (with 2FA the normal password will not work).")
                raise Exception(f"Nextcloud answered {e}")
            except NetFail as e:
                raise Exception(f"Cannot reach {self.base}: {e}")
            except Exception as e:
                raise Exception(f"{self.base} does not look like a Nextcloud address ({e})")
            if rows is None:
                raise Exception("Nextcloud files not found at this address (HTTP 404). Check the "
                                "Nextcloud URL and NC User.")
            try:
                free = int(rows[0]["quota-available-bytes"])
            except (ValueError, IndexError):
                free = -1
            return free if free >= 0 else None
        raise Exception(f"The server's certificate could not be verified: {last}")

    def mkdirs(self, rel_dir):
        parts, cur = [p for p in rel_dir.split("/") if p], ""
        for p in parts:
            cur = f"{cur}/{p}"
            if cur in self.made:
                continue
            try:
                self._req_retry("MKCOL", self._files_url(cur))
            except HttpFail as e:
                if e.code != 405:                     # 405 = already there
                    raise
            self.made.add(cur)

    def send(self, local, rel):
        """Uploads one file to rel (path inside the user's files). Returns "sent" or "already"."""
        st    = os.stat(local)
        size, mtime = st.st_size, int(st.st_mtime)
        self.mkdirs(rel.rsplit("/", 1)[0] if "/" in rel else "")
        with open(local, "rb") as fh:
            if size <= self.CHUNK:
                self._send_whole(fh, size, mtime, rel)
                self._unchanged(local, st)
            elif self._send_chunked(local, fh, st, size, mtime, rel) == "already":
                return "already"
            if size >= 5 * 1024 * 1024:
                self._verify(fh, size, rel)
        return "sent"

    # ── Internals ──

    @staticmethod
    def _unchanged(local, st):
        now = os.stat(local)
        if (now.st_size, now.st_mtime_ns) != (st.st_size, st.st_mtime_ns):
            raise FileChanged("the file changed while it was being sent - send it again")

    def _put(self, fh, offset, length, url, headers, what):
        """PUT with retries; progress of a failed attempt is taken back."""
        for n in range(self.TRIES):
            self._check_cancel()
            sent = [0]

            def on_read(k):
                sent[0] += k
                self.progress(k)
            try:
                return self._req("PUT", url, _FilePart(fh, offset, length, on_read, self.cancel.is_set)
                                 if length else b"", length, headers, timeout=300)
            except BaseException as e:
                self.progress(-sent[0])
                if (not isinstance(e, (NetFail, HttpFail)) or n == self.TRIES - 1
                        or not (self._transient(e) or getattr(e, "code", 0) == 423)):
                    raise
                wait = min(2 ** n, 30)
                self.status(f"{what}: connection problem ({e}), trying again in {wait}s "
                            f"({n + 2}/{self.TRIES})…")
                self._sleep(wait)

    def _send_whole(self, fh, size, mtime, rel):
        self._put(fh, 0, size, self._files_url(rel), {"X-OC-Mtime": str(mtime)}, "Sending")

    def _send_chunked(self, local, fh, st, size, mtime, rel):
        # bigger chunks for huge files (limit on their number); the layout depends on the size only
        chunk = min(max(self.CHUNK, -(-size // self.MAX_CHUNKS)), self.MAX_CHUNK)
        count = -(-size // chunk)
        if count > self.MAX_CHUNKS:
            raise Exception(f"file too big for HTTPS (max {human_size(self.MAX_CHUNK * self.MAX_CHUNKS)})")
        # Same file + same destination = same session, so an interrupted upload can continue
        sid   = "ncsender-" + hashlib.sha256(
            f"{self.base}|{self.user}|{rel}|{size}|{st.st_mtime_ns}|{chunk}".encode()).hexdigest()[:32]
        surl, dest = self._session_url(sid), {"Destination": self._files_url(rel)}

        # Finished earlier (e.g. the program was closed while the server was joining)?
        joining_since = self._pending_get(sid)
        have = self._propfind(surl, 1, ["getcontentlength"])
        if have is not None and joining_since and time.time() - joining_since < self._budget(size):
            self.log(f"HTTPS {sid}: the server may still be joining this file, waiting")
            self.progress(size)
            self._wait_joined(surl, sid, size, joining_since)
            have = self._propfind(surl, 1, ["getcontentlength"])
            self.progress(-size)
        if have is None and self._on_server(fh, size, mtime, rel):
            self._pending_set(sid, None)
            self.progress(size)
            return "already"

        sizes = {}
        if have is None:
            self._req_retry_mkcol(surl, dest)
        else:
            for row in have:
                try:
                    sizes[row["name"]] = int(row["getcontentlength"])
                except ValueError:
                    pass                              # the session folder itself / .file
        wanted = {f"{i + 1:05d}": (i * chunk, min(chunk, size - i * chunk)) for i in range(count)}
        for name in list(sizes):
            if name.isdigit() and name not in wanted:
                self._req_retry("DELETE", f"{surl}/{name}")

        done = [n for n, (_, ln) in wanted.items() if sizes.get(n) == ln]
        if done:
            self.log(f"HTTPS {sid}: continuing, {len(done)}/{count} chunks already on the server")
            self.progress(sum(wanted[n][1] for n in done), resumed=True)
        done = set(done)
        for name, (off, ln) in wanted.items():
            if name not in done:
                self._put(fh, off, ln, f"{surl}/{name}",
                          dict(dest, **{"OC-Total-Length": str(size)}), f"Part {int(name)}/{count}")
        self._unchanged_or_drop(local, st, surl)
        self._join(surl, sid, size, mtime, dest)
        return "sent"

    def _req_retry_mkcol(self, surl, dest):
        try:
            self._req_retry("MKCOL", surl, headers=dest)
        except HttpFail as e:
            if e.code != 405:
                raise

    def _unchanged_or_drop(self, local, st, surl):
        try:
            self._unchanged(local, st)
        except FileChanged:
            try:
                self._req("DELETE", surl)             # nothing is being joined yet - safe to remove
            except Exception:
                pass
            raise

    @staticmethod
    def _budget(size):
        """How long the server may keep joining before we give up waiting (slow disk: 5 MB/s)."""
        return 600 + size / 5e6

    def _join(self, surl, sid, size, mtime, dest):
        """Asks the server to join the chunks - and then waits for it, whatever the connection does."""
        headers = dict(dest, **{"OC-Total-Length": str(size), "X-OC-Mtime": str(mtime)})
        t0, n = time.time(), 0
        while n < 4:
            self._check_cancel()
            self._pending_set(sid, time.time())
            box = {}

            def move():
                try:
                    box["ok"] = self._req("MOVE", surl + "/.file", headers=headers,
                                          timeout=self.MOVE_TIMEOUT)
                except BaseException as e:
                    box["err"] = e
            th = threading.Thread(target=move, daemon=True)
            th.start()
            while th.is_alive():
                self._joining_status(t0)
                th.join(1)
                self._check_cancel()
            err = box.get("err")
            if err is None or (isinstance(err, HttpFail) and err.code == 404 and
                               self._propfind(surl, 0, ["resourcetype"]) is None):
                self._pending_set(sid, None)          # joined (404: an earlier request did it)
                return
            if isinstance(err, HttpFail) and err.code == 423:
                # locked: somebody else (official client?) is writing this file, or an earlier join runs
                if time.time() - t0 > self._budget(size):
                    raise err
                if self._wait_joined(surl, sid, size, t0, limit=30, t0=t0):
                    return
                continue                              # does not count as a try
            n += 1
            if isinstance(err, HttpFail) and (err.from_nextcloud or not self._transient(err)):
                # a real answer from Nextcloud: joining failed, the chunks are still there
                if n < 3 and self._transient(err):
                    self._sleep(5)
                    continue
                self._pending_set(sid, None)
                raise err
            if not self._transient(err):
                raise err
            # Connection dropped (Cloudflare 524 etc.) - the server is still working. Just wait.
            self.log(f"HTTPS {sid}: connection dropped while joining ({err}), waiting for the server")
            if self._wait_joined(surl, sid, size, t0, t0=t0):
                return
            self.log(f"HTTPS {sid}: not joined in time, asking again")
        raise Exception("the server did not finish joining the file. The sent parts stay there for "
                        "24 h - press SEND again to continue without sending them again")

    def _joining_status(self, t0):
        el = int(time.time() - t0)
        self.status(f"All sent. The server is joining the file… {el // 60}m {el % 60:02d}s "
                    f"(big files take a few minutes, do not send it again)", busy=True)

    def _wait_joined(self, surl, sid, size, since, limit=None, t0=None):
        """True when the chunk folder is gone = Nextcloud finished (it removes it as the last step)."""
        end, last = (time.time() + limit) if limit else (since + self._budget(size)), 0.0
        while time.time() < end:
            self._check_cancel()
            self._joining_status(t0 or since)
            if time.time() - last >= self.POLL_EVERY:
                last = time.time()
                try:
                    if self._propfind(surl, 0, ["resourcetype"]) is None:
                        self._pending_set(sid, None)
                        return True
                except (HttpFail, NetFail):
                    pass                              # offline for a moment - keep waiting
            self._sleep(1)
        return False

    def _stat(self, rel):
        rows = self._propfind(self._files_url(rel), 0, ["getcontentlength", "getlastmodified"])
        if not rows:
            return None
        import email.utils
        try:
            return (int(rows[0]["getcontentlength"]),
                    int(email.utils.parsedate_to_datetime(rows[0]["getlastmodified"]).timestamp()))
        except (ValueError, TypeError):
            return None

    def _on_server(self, fh, size, mtime, rel):
        """True if exactly this file is already at the destination."""
        if self._stat(rel) != (size, mtime):
            return False
        try:
            self._verify(fh, size, rel)
            return True
        except IncompleteFile:
            return False

    def _verify(self, fh, size, rel):
        """Reads pieces of the file back from the server (start, 6 in between, the very end) and
        compares them. The size alone is not enough: Nextcloud may report the full size of a
        file that is cut off on its disk."""
        self.status("Checking the file on the server…", busy=True)
        st = self._stat(rel)
        if not st or st[0] != size:
            raise IncompleteFile(f"the server has {st[0] if st else 'no file'} instead of {size} bytes")
        n = min(self.SAMPLE, size)
        offs = sorted({max(0, min(size - n, int((size - n) * i / 7))) for i in range(8)})
        for k, off in enumerate(offs):
            self.status(f"Checking the file on the server… {int(k / len(offs) * 100)}%", busy=True)
            fh.seek(off)
            mine = fh.read(n)
            for attempt in range(3):
                try:
                    code, _, got = self._req("GET", self._files_url(rel), timeout=120, limit=n + 1,
                                             headers={"Range": f"bytes={off}-{off + n - 1}"})
                except (HttpFail, NetFail) as e:
                    code, got = 0, str(e)
                if code == 206 and got == mine:
                    break
                self._sleep(2)
            else:
                raise IncompleteFile(f"the file on the server is damaged or cut off (checked at "
                                     f"{human_size(off)})" + (f": {got}" if code == 0 else ""))

    # remembers when joining was requested, so that a restarted program does not ask twice

    @staticmethod
    def _pending_load():
        try:
            with open(RESUME_FILE, encoding="utf-8") as f:
                d = json.load(f)
            return {k: v for k, v in d.items() if time.time() - float(v) < 2 * 86400}
        except Exception:
            return {}

    def _pending_get(self, sid):
        return self._pending_load().get(sid)

    def _pending_set(self, sid, when):
        d = self._pending_load()
        if when is None:
            if sid not in d:
                return
            d.pop(sid)
        else:
            d[sid] = when
        try:
            with open(RESUME_FILE, "w", encoding="utf-8") as f:
                json.dump(d, f)
        except Exception:
            pass


class IncompleteFile(Exception):
    pass


def in_synced_folder(path):
    """Folder synced by the official Nextcloud client that contains path, or None."""
    d = path if os.path.isdir(path) else os.path.dirname(path)
    while True:
        try:
            if any(re.fullmatch(r"\._?sync_.*\.db", f) for f in os.listdir(d)):
                return d
        except OSError:
            pass
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up


class _Uploader:
    def __init__(self):
        self._from_threads = queue.Queue()
        super().__init__()
        self.withdraw()          # keep hidden until fully built and sized
        self.title("Nextcloud SFTP Uploader")
        self.configure(bg=BG)
        self.resizable(True, True)

        _icon_dir = os.path.dirname(os.path.abspath(__file__))
        for name in ("icon.ico", "icon.png"):
            _p = os.path.join(_icon_dir, name)
            if os.path.exists(_p):
                try:
                    if name.endswith(".ico"):
                        self.iconbitmap(_p)
                        self.iconbitmap(default=_p)     # also for dialogs / Toplevels
                    else:
                        self.iconphoto(True, tk.PhotoImage(file=_p))
                except Exception:
                    pass
                break

        self.cfg               = load_config()
        self.kr_ok             = kr_available()
        self.cancel_flag       = threading.Event()
        self.selected_paths    = []
        self.remember_var      = tk.BooleanVar(value=self.cfg.get("remember", False))
        self.remember_sudo_var = tk.BooleanVar(value=self.cfg.get("remember_sudo", False))
        self.auth_var          = tk.StringVar(value="password")   # "password" | "key"
        self.mode_var          = tk.StringVar(value="sftp")       # "sftp" | "https"
        self._ssh_only         = []       # widgets that only matter for SFTP
        self._active_chan      = None
        self._min_h            = 0
        self._kr_acct          = ""
        self._startup_msg      = None

        self._build_ui()
        self._setup_dnd()
        self._migrate_plaintext()
        self._load_saved()
        self._on_auth_change(initial=True)
        self._on_mode_change(initial=True)
        self._fit_window()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.deiconify()
        self.after(150, self._show_startup_msg)
        self._run_from_threads()

    def after(self, ms, func=None, *args):
        """Like Tk's after(), but safe to call from worker threads: with Tk 9 (newer Python versions)
        such calls may never run, so they go through a queue read by the window's own thread."""
        if func is not None and threading.current_thread() is not threading.main_thread():
            self._from_threads.put((func, args))
            return None
        return super().after(ms, func, *args)

    def _run_from_threads(self):
        try:
            for _ in range(200):
                func, args = self._from_threads.get_nowait()
                try:
                    func(*args)
                except Exception:
                    self.report_callback_exception(*sys.exc_info())
        except queue.Empty:
            pass
        self.after(30, self._run_from_threads)

    # ── Layout ───────────────────────────────────────────────────────────────

    def _fit_window(self, extra_h=0):
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w = min(800, sw - 80)
        h = min(self.winfo_reqheight() + 20 + extra_h, sh - 80)
        first = not self._min_h
        if first:
            self._min_h = h
            try:                                    # restore the size from the last session
                sw_s, sh_s = str(self.cfg.get("win_size", "")).split("x")
                w = max(680, min(int(sw_s), sw - 20))
                h = max(h, min(int(sh_s), sh - 60))
            except (ValueError, TypeError):
                pass
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        self.minsize(680, self._min_h)

    def _on_close(self):
        try:                                        # remember the window size (not when maximized)
            if self.state() == "normal":
                c = load_config()
                c["win_size"] = f"{self.winfo_width()}x{self.winfo_height()}"
                save_config(c)
        except Exception:
            pass
        self.destroy()

    def _expand_for_status(self):
        self.update_idletasks()
        needed = self.winfo_reqheight() + 20
        cur_h  = self.winfo_height()
        if needed > cur_h:
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            new_h  = min(needed, sh - 80)
            x = (sw - self.winfo_width()) // 2
            y = (sh - new_h) // 2
            self.geometry(f"{self.winfo_width()}x{new_h}+{x}+{y}")

    def _section(self, parent, title, row, col=0):
        tk.Label(parent, text=title, font=("Consolas", 9, "bold"),
                 bg=BG, fg=FG2).grid(row=row, column=col, sticky="w",
                                     padx=16 if col == 0 else 6, pady=(10, 2))

    def _field(self, parent, var, row, label, show=""):
        tk.Label(parent, text=label, font=FONT, bg=BG2, fg=FG2,
                 width=20, anchor="w").grid(row=row, column=0, sticky="w", padx=(12, 0), pady=2)
        e = tk.Entry(parent, textvariable=var, show=show,
                     font=FONT, bg=BG3, fg=FG, insertbackground=FG, relief="flat", bd=4)
        e.grid(row=row, column=1, sticky="ew", padx=(6, 12), pady=2)
        return e

    def _set_status(self, msg, color=FG2):
        self.status_var.set(msg)
        self.status_lbl.configure(fg=color)
        self.after(10, self._expand_for_status)

    def _show_startup_msg(self):
        if self._startup_msg:
            self._set_status(*self._startup_msg)
        elif DND_ERR:
            self._set_status(f"⚠ Drag & drop disabled: {DND_ERR}  (details: ~/NCSender_dnd.log)", WARNING)
        elif not self.kr_ok:
            self._set_status("⚠ No system keyring available – passwords cannot be saved "
                             "(you'll have to type them each time).", WARNING)

    def _reset_buttons(self):
        self.btn_send.configure(state="normal")
        self.btn_cancel.configure(state="disabled")
        self.btn_cleanup.configure(state="disabled" if self._https() else "normal")
        for b in self.mode_btns:
            b.configure(state="normal")
        self._busy_bar(False)

    def _busy_bar(self, on):
        """Moving bar for stages where the server gives no percentage."""
        if on and str(self.pbar["mode"]) != "indeterminate":
            self.pbar.configure(mode="indeterminate", variable="")
            self.pbar.start(15)
        elif not on and str(self.pbar["mode"]) != "determinate":
            self.pbar.stop()
            self.pbar.configure(mode="determinate", variable=self.progress_var)

    @staticmethod
    def _logo_half(x, width):
        """0 = left half, 1 = right half."""
        return 0 if x < width / 2 else 1

    def _open_url(self, url):
        import webbrowser
        try:
            webbrowser.open(url)
        except Exception:
            pass

    @staticmethod
    def _lighten_half(img, x1, x2, amount=0.15):
        """Copy of img with columns x1..x2 brightened (transparent pixels stay transparent)."""
        w, h = img.width(), img.height()
        out = img.copy()
        rows, clear = [], []
        for y in range(h):
            row = []
            for x in range(x1, x2):
                if img.transparency_get(x, y):
                    row.append("#000000")
                    clear.append((x, y))
                    continue
                v = img.get(x, y)
                if isinstance(v, str):
                    v = v.split()
                r, g, b = (int(c) for c in list(v)[:3])
                r += int((255 - r) * amount)
                g += int((255 - g) * amount)
                b += int((255 - b) * amount)
                row.append("#%02x%02x%02x" % (r, g, b))
            rows.append("{" + " ".join(row) + "}")
        out.put(" ".join(rows), to=(x1, 0))
        for x, y in clear:
            out.transparency_set(x, y, True)
        return out

    def _build_logo(self, parent, img):
        """Logo banner split in half: left -> Facebook, right -> GitHub; hovered half brightens."""
        w, h = img.width(), img.height()
        cv = tk.Canvas(parent, width=w, height=h, bg=BG, bd=0,
                       highlightthickness=0, cursor="hand2")
        item = cv.create_image(0, 0, image=img, anchor="nw")
        try:
            imgs = [img,
                    self._lighten_half(img, 0, w // 2),
                    self._lighten_half(img, w // 2, w)]
        except Exception:
            imgs = [img, img, img]            # highlight unavailable -> still clickable
        self._logo_imgs = imgs                # keep references alive
        urls = (FACEBOOK_URL, GITHUB_URL)
        state = {"half": -1}

        def show(half):
            if half != state["half"]:
                state["half"] = half
                cv.itemconfigure(item, image=imgs[half + 1])

        cv.bind("<Motion>", lambda e: show(self._logo_half(e.x, w)))
        cv.bind("<Leave>",  lambda e: show(-1))
        cv.bind("<Button-1>", lambda e: self._open_url(urls[self._logo_half(e.x, w)]))
        return cv

    # ── Build UI ─────────────────────────────────────────────────────────────

    def _build_ui(self):
        self.columnconfigure(0, weight=1)

        hdr = tk.Frame(self, bg=BG, pady=10)
        hdr.grid(row=0, column=0, sticky="ew", padx=16)
        tk.Label(hdr, text="⬆  NEXTCLOUD SFTP UPLOADER",
                 font=FONT_XL, bg=BG, fg=ACCENT).pack(side="left")

        _logo_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "created.png")
        if os.path.exists(_logo_path):
            try:
                img = tk.PhotoImage(file=_logo_path).subsample(4, 4)
                self._logo_img = img
                box = tk.Frame(hdr, bg=BG)
                box.pack(side="right", padx=(10, 0))
                self._build_logo(box, img).pack()
                web = tk.Label(box, text="itguy.com.pl", font=FONT_SM, bg=BG, fg=FG2, cursor="hand2")
                web.pack()
                web.bind("<Button-1>", lambda e: self._open_url(WEBSITE_URL))
                web.bind("<Enter>", lambda e: web.configure(fg=ACCENT))
                web.bind("<Leave>", lambda e: web.configure(fg=FG2))
            except Exception:
                pass

        cols = tk.Frame(self, bg=BG)
        cols.grid(row=1, column=0, sticky="ew")
        cols.columnconfigure(0, weight=1)
        cols.columnconfigure(1, weight=1)

        mode_f = tk.Frame(cols, bg=BG2)
        mode_f.grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(4, 0))
        tk.Label(mode_f, text="Send via:", font=FONT, bg=BG2, fg=FG2).pack(
            side="left", padx=(12, 8), pady=6)
        self.mode_btns = []
        for txt, val in (("SFTP – home network (fastest)", "sftp"),
                         ("HTTPS – from anywhere", "https")):
            rb = tk.Radiobutton(mode_f, text=txt, value=val, variable=self.mode_var,
                                font=FONT, bg=BG2, fg=FG, selectcolor=BG3,
                                activebackground=BG2, activeforeground=FG, cursor="hand2",
                                command=self._on_mode_change)
            rb.pack(side="left", padx=(0, 14))
            self.mode_btns.append(rb)

        self._section(cols, "🔑  SSH / SFTP", 1)
        ssh_f = tk.Frame(cols, bg=BG2)
        ssh_f.grid(row=2, column=0, sticky="nsew", padx=(16, 6), pady=(0, 4))
        ssh_f.columnconfigure(1, weight=1)

        self.ssh_host_var  = tk.StringVar()
        self.ssh_port_var  = tk.StringVar(value="22")
        self.ssh_user_var  = tk.StringVar()
        self.ssh_pass_var  = tk.StringVar()
        self.key_path_var  = tk.StringVar()
        self.key_pass_var  = tk.StringVar()
        self.sudo_pass_var = tk.StringVar()

        self._field(ssh_f, self.ssh_host_var,  0, "Host:")
        self._field(ssh_f, self.ssh_port_var,  1, "Port:")
        self._field(ssh_f, self.ssh_user_var,  2, "SSH User:")

        auth_row = tk.Frame(ssh_f, bg=BG2)
        auth_row.grid(row=3, column=0, columnspan=2, sticky="w", padx=10, pady=(4, 0))
        tk.Label(auth_row, text="Login with:", font=FONT, bg=BG2, fg=FG2).pack(side="left", padx=(2, 8))
        for txt, val in (("Password", "password"), ("Key file", "key")):
            tk.Radiobutton(auth_row, text=txt, value=val, variable=self.auth_var,
                           font=FONT, bg=BG2, fg=FG, selectcolor=BG3,
                           activebackground=BG2, activeforeground=FG, cursor="hand2",
                           command=self._on_auth_change).pack(side="left", padx=(0, 10))

        self.pass_f = tk.Frame(ssh_f, bg=BG2)
        self.pass_f.grid(row=4, column=0, columnspan=2, sticky="ew")
        self.pass_f.columnconfigure(1, weight=1)
        self._field(self.pass_f, self.ssh_pass_var, 0, "SSH Password:", show="*")

        self.key_f = tk.Frame(ssh_f, bg=BG2)
        self.key_f.grid(row=4, column=0, columnspan=2, sticky="ew")
        self.key_f.columnconfigure(1, weight=1)
        tk.Label(self.key_f, text="Private key:", font=FONT, bg=BG2, fg=FG2,
                 width=20, anchor="w").grid(row=0, column=0, sticky="w", padx=(12, 0), pady=2)
        tk.Entry(self.key_f, textvariable=self.key_path_var, font=FONT, bg=BG3, fg=FG,
                 insertbackground=FG, relief="flat", bd=4).grid(
                 row=0, column=1, sticky="ew", padx=(6, 4), pady=2)
        tk.Button(self.key_f, text="Browse…", font=FONT_SM, bg=BG3, fg=FG,
                  activebackground=ACCENT, activeforeground="white",
                  relief="flat", bd=0, padx=8, pady=3, cursor="hand2",
                  command=self._pick_key).grid(row=0, column=2, padx=(0, 12))
        self._field(self.key_f, self.key_pass_var, 1, "Key passphrase:", show="*")
        tk.Label(self.key_f, text="passphrase: leave empty if key is not encrypted",
                 font=FONT_SM, bg=BG2, fg=FG2).grid(
                 row=2, column=0, columnspan=3, sticky="w", padx=12, pady=(0, 2))

        self._field(ssh_f, self.sudo_pass_var, 5, "sudo Password:", show="*")

        tk.Checkbutton(ssh_f, text="Remember sudo password (system keyring)",
                       variable=self.remember_sudo_var,
                       font=FONT_SM, bg=BG2, fg=FG2, selectcolor=BG3,
                       activebackground=BG2, activeforeground=FG, cursor="hand2",
                       command=self._on_remember_sudo_toggle).grid(
                       row=6, column=0, columnspan=2, sticky="w", padx=10, pady=(2, 0))
        tk.Label(ssh_f, text="note: sudo = root access on the server, use with care",
                 font=FONT_SM, bg=BG2, fg=WARNING).grid(
                 row=7, column=0, columnspan=2, sticky="w", padx=12, pady=(0, 2))

        tk.Checkbutton(ssh_f, text="Remember login credentials (system keyring)",
                       variable=self.remember_var,
                       font=FONT_SM, bg=BG2, fg=FG2, selectcolor=BG3,
                       activebackground=BG2, activeforeground=FG, cursor="hand2",
                       command=self._on_remember_toggle).grid(
                       row=8, column=0, columnspan=2, sticky="w", padx=10, pady=(0, 4))

        btn_row = tk.Frame(ssh_f, bg=BG2)
        btn_row.grid(row=9, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 10))
        btn_row.columnconfigure(0, weight=1)
        btn_row.columnconfigure(1, weight=1)
        tk.Button(btn_row, text="Test connection",
                  font=FONT, bg=BG3, fg=FG,
                  activebackground=ACCENT, activeforeground="white",
                  relief="flat", bd=0, pady=4, cursor="hand2",
                  command=self._test_connection).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        tk.Button(btn_row, text="Forget saved passwords",
                  font=FONT, bg=BG3, fg=WARNING,
                  activebackground=WARNING, activeforeground="white",
                  relief="flat", bd=0, pady=4, cursor="hand2",
                  command=self._forget_saved).grid(row=0, column=1, sticky="ew", padx=(4, 0))

        self.ssh_f, self.ssh_btn_row = ssh_f, btn_row
        self._section(cols, "☁  NEXTCLOUD", 1, col=1)
        right = tk.Frame(cols, bg=BG)
        right.grid(row=2, column=1, sticky="nsew", padx=(6, 16), pady=(0, 4))
        nc_f = tk.Frame(right, bg=BG2)
        nc_f.pack(fill="x")
        nc_f.columnconfigure(1, weight=1)

        self.nc_user_var = tk.StringVar()
        self.nc_data_var = tk.StringVar(value="/var/www/html/nextcloud/data")
        self.nc_occ_var  = tk.StringVar(value="/var/www/html/nextcloud/occ")
        self.remote_var  = tk.StringVar(value="/")
        self.tmp_var     = tk.StringVar(value="/tmp")

        self.share_var       = tk.BooleanVar(value=True)
        self.nc_url_var      = tk.StringVar()
        self.nc_app_pass_var = tk.StringVar()
        self.share_token_var = tk.StringVar()
        self.share_pw_var    = tk.StringVar()
        self.share_days_var  = tk.StringVar()
        self.share_label_var = tk.StringVar()

        self._field(nc_f, self.nc_url_var,      0, "Nextcloud URL:")
        self._field(nc_f, self.nc_user_var,     1, "NC User:")
        self._field(nc_f, self.nc_app_pass_var, 2, "NC app password:", show="*")
        self._field(nc_f, self.remote_var,      3, "Target folder:")
        tk.Button(nc_f, text="Browse…", font=FONT_SM, bg=BG3, fg=FG,
                  activebackground=ACCENT, activeforeground="white", relief="flat", bd=0,
                  padx=8, pady=2, cursor="hand2", command=self._browse_target).grid(
                  row=3, column=2, padx=(0, 12))
        self._ssh_only += [
            self._field(nc_f, self.nc_data_var, 4, "data/ path:"),
            self._field(nc_f, self.nc_occ_var,  5, "occ path:"),
            self._field(nc_f, self.tmp_var,     6, "Server temp dir:")]
        for w in nc_f.grid_slaves(column=1):             # only Target folder has a button next to it
            if int(w.grid_info()["row"]) != 3:
                w.grid(columnspan=2)

        tk.Label(nc_f, text='target: e.g. "/" or "/SHARE"\n'
                            "app password: NC Settings → Security",
                 font=FONT_SM, bg=BG2, fg=FG2, justify="left").grid(
                 row=7, column=0, columnspan=3, sticky="w", padx=12, pady=(2, 6))

        # ── Share link panel (right column, under NEXTCLOUD) ──
        tk.Label(right, text="🔗  SHARE LINK", font=("Consolas", 9, "bold"),
                 bg=BG, fg=FG2).pack(anchor="w", pady=(10, 2))
        share_f = tk.Frame(right, bg=BG2)
        share_f.pack(fill="x")
        share_f.columnconfigure(0, weight=1)
        tk.Checkbutton(share_f, text="Create public share link after upload",
                       variable=self.share_var,
                       font=FONT_SM, bg=BG2, fg=FG2, selectcolor=BG3,
                       activebackground=BG2, activeforeground=FG, cursor="hand2",
                       command=self._on_share_toggle).grid(
                       row=0, column=0, sticky="w", padx=10, pady=(6, 6))

        self.share_opts = tk.Frame(share_f, bg=BG2)
        self.btn_retry_share = tk.Button(
            share_f, text="↻  Retry share link", font=FONT_SM, bg=BG3, fg=WARNING,
            activebackground=WARNING, activeforeground="white", relief="flat", bd=0,
            pady=4, cursor="hand2", state="disabled", command=self._retry_share)
        self.btn_retry_share.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 4))
        self.btn_browse = tk.Button(
            share_f, text="📋  Browse share links", font=FONT_SM, bg=BG3, fg=FG,
            activebackground=ACCENT, activeforeground="white", relief="flat", bd=0,
            pady=4, cursor="hand2", command=self._browse_links)
        self.btn_browse.grid(row=3, column=0, sticky="ew", padx=12, pady=(0, 8))
        self.share_opts.grid(row=1, column=0, sticky="ew")
        self.share_opts.columnconfigure(1, weight=1)
        self._field(self.share_opts, self.share_token_var, 2, "Custom token:")
        self._field(self.share_opts, self.share_pw_var,    3, "Link password:", show="*")
        self._field(self.share_opts, self.share_days_var,  4, "Expires in days:")
        self._field(self.share_opts, self.share_label_var, 5, "Link label:")
        tk.Label(self.share_opts,
                 text="token: a-z 0-9 - (admin must enable)\n"
                      "empty field = default / random token",
                 font=FONT_SM, bg=BG2, fg=FG2, justify="left").grid(
                 row=6, column=0, columnspan=2, sticky="w", padx=12, pady=(2, 8))

        self._section(self, "📁  WHAT TO SEND" + ("   (drag & drop files/folders onto the window)" if DND_OK else ""), 2)
        loc = tk.Frame(self, bg=BG2)
        loc.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 4))
        loc.columnconfigure(0, weight=1)

        top = tk.Frame(loc, bg=BG2)
        top.grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 4))
        top.columnconfigure(0, weight=1)

        self.local_var = tk.StringVar()
        tk.Entry(top, textvariable=self.local_var, font=FONT,
                 bg=BG3, fg=FG, insertbackground=FG, relief="flat", bd=4).grid(
                 row=0, column=0, sticky="ew")

        for col, (txt, cmd) in enumerate([("File(s)", self._pick_files),
                                          ("Folder",  self._pick_dir),
                                          ("Clear",   self._clear_paths)]):
            tk.Button(top, text=txt, font=FONT_SM, bg=BG3, fg=FG,
                      relief="flat", bd=0, padx=10, pady=4, cursor="hand2",
                      command=cmd).grid(row=0, column=col+1, padx=(5, 0))

        lf = tk.Frame(loc, bg=BG3)
        lf.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 10))
        lf.columnconfigure(0, weight=1)

        self.file_list = tk.Listbox(lf, font=FONT_SM, bg=BG3, fg=FG2,
                                    selectbackground=ACCENT, selectforeground="white",
                                    relief="flat", bd=0, height=3)
        self.file_list.grid(row=0, column=0, sticky="ew")
        sb = tk.Scrollbar(lf, command=self.file_list.yview, bg=BG3)
        sb.grid(row=0, column=1, sticky="ns")
        self.file_list.configure(yscrollcommand=sb.set)

        self._section(self, "📊  PROGRESS", 4)
        pf = tk.Frame(self, bg=BG2)
        pf.grid(row=5, column=0, sticky="ew", padx=16, pady=(0, 4))
        pf.columnconfigure(0, weight=1)

        self.progress_var = tk.DoubleVar()
        self.pbar = ttk.Progressbar(pf, variable=self.progress_var, maximum=100)
        self.pbar.grid(
            row=0, column=0, sticky="ew", padx=12, pady=(8, 4))

        info_row = tk.Frame(pf, bg=BG2)
        info_row.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 10))
        info_row.columnconfigure(0, weight=1)

        self.status_var = tk.StringVar(value="Ready.")
        self.status_lbl = tk.Label(info_row, textvariable=self.status_var,
                                   font=FONT_SM, bg=BG2, fg=FG2,
                                   anchor="w", wraplength=700, justify="left")
        self.status_lbl.grid(row=0, column=0, sticky="ew")

        self.speed_var = tk.StringVar(value="")
        tk.Label(info_row, textvariable=self.speed_var,
                 font=FONT_SM, bg=BG2, fg=ACCENT, anchor="e").grid(
                 row=0, column=1, sticky="e", padx=(8, 0))

        style = ttk.Style()
        style.theme_use("default")
        style.configure("TProgressbar", troughcolor=BG3, background=ACCENT, thickness=10)

        bf = tk.Frame(self, bg=BG)
        bf.grid(row=6, column=0, sticky="ew", padx=16, pady=(4, 14))
        for c in range(3):
            bf.columnconfigure(c, weight=1)

        self.btn_send = tk.Button(bf, text="⬆  SEND VIA SFTP",
                                  font=FONT_LG, bg=ACCENT, fg="white",
                                  activebackground=ACCENT2, activeforeground="white",
                                  relief="flat", bd=0, pady=9, cursor="hand2",
                                  command=self._start_upload)
        self.btn_send.grid(row=0, column=0, sticky="ew", padx=(0, 5))

        self.btn_cancel = tk.Button(bf, text="✕  Cancel",
                                    font=FONT_LG, bg=BG3, fg=FG2,
                                    activebackground=ERROR, activeforeground="white",
                                    relief="flat", bd=0, pady=9, cursor="hand2",
                                    state="disabled", command=self._cancel)
        self.btn_cancel.grid(row=0, column=1, sticky="ew", padx=(5, 5))

        self.btn_cleanup = tk.Button(bf, text="🗑  Clean tmp",
                                     font=FONT_LG, bg=BG3, fg=WARNING,
                                     activebackground=WARNING, activeforeground="white",
                                     relief="flat", bd=0, pady=9, cursor="hand2",
                                     command=self._start_cleanup)
        self.btn_cleanup.grid(row=0, column=2, sticky="ew", padx=(5, 0))

    # ── SFTP / HTTPS switch ──────────────────────────────────────────────────

    def _https(self):
        return self.mode_var.get() == "https"

    def _on_mode_change(self, initial=False):
        """HTTPS needs only the Nextcloud fields, so the SSH ones are greyed out."""
        state = "disabled" if self._https() else "normal"

        def walk(w):
            for c in w.winfo_children():
                if c is self.ssh_btn_row:
                    continue
                if isinstance(c, (tk.Entry, tk.Button, tk.Radiobutton)):
                    self._grey(c, state)
                walk(c)
        walk(self.ssh_f)
        for w in self._ssh_only:
            self._grey(w, state)
        self.btn_send.configure(text="⬆  SEND VIA " + ("HTTPS" if self._https() else "SFTP"))
        self.btn_cleanup.configure(state=state)
        if not initial:
            self._set_status("HTTPS: sends through the Nextcloud URL, works from any network. "
                             "SSH and sudo are not used." if self._https() else
                             "SFTP: sends straight to the server over SSH (home network).", FG2)
            if self.remember_var.get():
                self._save_cfg()

    @staticmethod
    def _grey(w, state):
        w.configure(state=state)
        if isinstance(w, tk.Entry):
            w.configure(disabledbackground=BG2, disabledforeground="#475569")

    # ── Auth UI ──────────────────────────────────────────────────────────────

    def _on_auth_change(self, initial=False):
        if self.auth_var.get() == "key":
            self.pass_f.grid_remove()
            self.key_f.grid()
            if not self.key_path_var.get().strip():
                self.key_path_var.set(default_key_path())
        else:
            self.key_f.grid_remove()
            self.pass_f.grid()
        if not initial:
            self._min_h = 0
            self.after(10, self._fit_window)
            if self.remember_var.get():
                self._save_cfg()

    def _pick_key(self):
        ssh_dir = os.path.join(os.path.expanduser("~"), ".ssh")
        path = filedialog.askopenfilename(
            title="Select private key file",
            initialdir=ssh_dir if os.path.isdir(ssh_dir) else os.path.expanduser("~"))
        if path:
            self.key_path_var.set(path)

    # ── Config + keyring ─────────────────────────────────────────────────────

    @staticmethod
    def _acct_of(user, host):
        return f"{user.strip()}@{host.strip()}"

    def _acct(self):
        return self._acct_of(self.ssh_user_var.get(), self.ssh_host_var.get())

    @staticmethod
    def _kr_forget_acct(acct):
        for prefix in ("ssh", "keypass", "ncapp", "sharepw", "sudo"):
            kr_delete(f"{prefix}:{acct}")

    def _kr_store(self, prefix, acct, value):
        """Save value to keyring, or delete the entry if empty. Returns success."""
        if value:
            return kr_set(f"{prefix}:{acct}", value)
        kr_delete(f"{prefix}:{acct}")
        return True

    def _migrate_plaintext(self):
        """Move passwords left in plaintext by v9/v10 into the keyring and scrub the file."""
        c = self.cfg
        legacy = {"ssh_password": "ssh", "key_passphrase": "keypass", "sudo_password": "sudo"}
        present = [k for k in legacy if k in c]
        if not present or not self.kr_ok:
            return
        acct = self._acct_of(c.get("ssh_user", ""), c.get("ssh_host", ""))
        moved, ok = 0, True
        for k in present:
            val = c.get(k)
            if val and acct != "@":
                if kr_set(f"{legacy[k]}:{acct}", val):
                    moved += 1
                else:
                    ok = False
        if ok:
            for k in present:
                c.pop(k, None)
            save_config(c)
            if moved:
                self._startup_msg = (
                    f"✓ {moved} saved password(s) moved from the config file to the system keyring.",
                    SUCCESS)

    def _load_saved(self):
        c = self.cfg
        rem, rem_s = c.get("remember", False), c.get("remember_sudo", False)

        if rem:
            self.ssh_port_var.set(c.get("ssh_port", "22"))
            self.auth_var.set(c.get("auth_method", "password"))
            self.key_path_var.set(c.get("key_path", ""))
            self.nc_user_var.set(c.get("nc_user", ""))
            self.nc_data_var.set(c.get("nc_data", "/var/www/html/nextcloud/data"))
            self.nc_occ_var.set(c.get("nc_occ",  "/var/www/html/nextcloud/occ"))
            self.remote_var.set(c.get("remote",  "/"))
            self.tmp_var.set(c.get("tmp_dir", "/tmp"))
            self.nc_url_var.set(c.get("nc_url", ""))
            self.mode_var.set("https" if c.get("send_via") == "https" else "sftp")
        else:
            self.ssh_port_var.set("22")
            self.nc_data_var.set("/var/www/html/nextcloud/data")
            self.nc_occ_var.set("/var/www/html/nextcloud/occ")
            self.remote_var.set("/")

        if rem or rem_s:
            self.ssh_host_var.set(c.get("ssh_host", ""))
            self.ssh_user_var.set(c.get("ssh_user", ""))
            acct = self._acct()
            self._kr_acct = acct
            if self.kr_ok:
                if rem:
                    self.ssh_pass_var.set(kr_get(f"ssh:{acct}"))
                    self.key_pass_var.set(kr_get(f"keypass:{acct}"))
                    self.nc_app_pass_var.set(kr_get(f"ncapp:{acct}"))
                if rem_s:
                    self.sudo_pass_var.set(kr_get(f"sudo:{acct}"))

    def _no_keyring_warning(self, var):
        messagebox.showwarning(
            "No system keyring",
            "No system keyring is available on this computer, so passwords can't be "
            "stored safely. They will not be saved.")
        var.set(False)

    def _on_remember_toggle(self):
        if self.remember_var.get() and not self.kr_ok:
            self._no_keyring_warning(self.remember_var)
            return
        self._save_cfg()

    def _on_remember_sudo_toggle(self):
        if self.remember_sudo_var.get() and not self.kr_ok:
            self._no_keyring_warning(self.remember_sudo_var)
            return
        self._save_cfg()

    def _save_cfg(self):
        rem, rem_s = self.remember_var.get(), self.remember_sudo_var.get()
        acct = self._acct()
        ok = True

        # host/user changed -> drop entries stored under the old account name
        if self.kr_ok and self._kr_acct and self._kr_acct != acct:
            self._kr_forget_acct(self._kr_acct)
        self._kr_acct = acct

        data = {"remember": rem, "remember_sudo": rem_s}
        if rem or rem_s:
            data["ssh_host"] = self.ssh_host_var.get()
            data["ssh_user"] = self.ssh_user_var.get()
        if rem:
            data.update({
                "ssh_port":    self.ssh_port_var.get(),
                "auth_method": self.auth_var.get(),
                "key_path":    self.key_path_var.get(),
                "nc_user":     self.nc_user_var.get(),
                "nc_data":     self.nc_data_var.get(),
                "nc_occ":      self.nc_occ_var.get(),
                "remote":      self.remote_var.get(),
                "tmp_dir":     self.tmp_var.get(),
                "nc_url":        self.nc_url_var.get(),
                "send_via":      self.mode_var.get(),
            })
        if self.kr_ok:
            if rem:
                ok &= self._kr_store("ssh",     acct, self.ssh_pass_var.get())
                ok &= self._kr_store("keypass", acct, self.key_pass_var.get())
                ok &= self._kr_store("ncapp",   acct, self.nc_app_pass_var.get())
            else:
                kr_delete(f"ssh:{acct}")
                kr_delete(f"keypass:{acct}")
                kr_delete(f"ncapp:{acct}")
                kr_delete(f"sharepw:{acct}")
            if rem_s:
                ok &= self._kr_store("sudo", acct, self.sudo_pass_var.get())
            else:
                kr_delete(f"sudo:{acct}")
        data["win_size"] = load_config().get("win_size", self.cfg.get("win_size", ""))
        save_config(data)   # never contains passwords
        if not ok:
            self.after(0, lambda: self._set_status(
                "⚠ Could not write to the system keyring – passwords not saved.", WARNING))
        return ok

    def _forget_saved(self):
        if not messagebox.askyesno(
                "Forget saved passwords",
                "Delete all saved passwords (SSH, key passphrase, sudo) from the system "
                "keyring and the config file?\n\nHost, user and paths stay in the form."):
            return
        for acct in {self._kr_acct, self._acct()}:
            if acct:                     # "@" = HTTPS only, no SSH host/user filled in
                self._kr_forget_acct(acct)
        self.remember_var.set(False)
        self.remember_sudo_var.set(False)
        self.ssh_pass_var.set("")
        self.key_pass_var.set("")
        self.sudo_pass_var.set("")
        self.nc_app_pass_var.set("")
        self.share_pw_var.set("")
        self._kr_acct = ""
        save_config({"remember": False, "remember_sudo": False,
                     "win_size": load_config().get("win_size", "")})
        self._set_status("✓ Saved passwords deleted.", SUCCESS)

    # ── SSH helpers ──────────────────────────────────────────────────────────

    def _load_pkey(self):
        import paramiko
        path = os.path.expanduser(self.key_path_var.get().strip())
        if not path:
            raise Exception("No private key file selected.")
        if not os.path.isfile(path):
            raise Exception(f"Key file not found: {path}")
        passphrase = self.key_pass_var.get() or None
        last_err = None
        for cls_name in ("Ed25519Key", "RSAKey", "ECDSAKey", "DSSKey"):
            cls = getattr(paramiko, cls_name, None)
            if cls is None:
                continue
            try:
                return cls.from_private_key_file(path, password=passphrase)
            except paramiko.PasswordRequiredException:
                raise Exception("Key is encrypted – enter the key passphrase.")
            except Exception as e:
                last_err = e
        raise Exception(
            f"Cannot load key ({last_err}). Check the passphrase and that this is a "
            f"private key in OpenSSH/PEM format (not .pub; PuTTY .ppk must be converted).")

    def _ask_on_main(self, func):
        """Runs func() (a dialog) in the GUI thread and returns its result.
        Safe to call from the worker threads (connection test, upload, cleanup)."""
        if threading.current_thread() is threading.main_thread():
            return func()
        box, done = {}, threading.Event()

        def run():
            try:
                box["r"] = func()
            except Exception as e:
                box["e"] = e
            finally:
                done.set()
        self.after(0, run)
        done.wait()
        if "e" in box:
            raise box["e"]
        return box.get("r")

    def _verify_host_key(self, host, port, key):
        """Trust-on-first-use host key check. Raises if the key is not trusted - this happens
        BEFORE any password or key is sent to the server."""
        import paramiko
        name  = hostkey_name(host, port)
        ktype = key.get_name()
        fp    = host_fingerprint(key)
        hk = paramiko.HostKeys()
        try:
            hk.load(KNOWN_HOSTS_FILE)
        except IOError:
            pass                                   # no file yet
        entry = hk.lookup(name)
        if entry is not None and entry.get(ktype) == key:
            return                                 # known server, same key

        if entry is None:
            ask = lambda: messagebox.askyesno(
                "New server - verify host key",
                f"First connection to {name}.\n\n"
                f"Server key ({ktype}):\n{fp}\n\n"
                "Make sure this is YOUR server: compare the fingerprint with the one on the server, e.g.\n"
                "  ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub\n\n"
                "Trust this server and remember it?",
                icon="question", default="no", parent=self)
        else:
            old = "\n".join(f"  {k}: {host_fingerprint(v)}" for k, v in entry.items())
            ask = lambda: messagebox.askyesno(
                "WARNING - host key changed!",
                f"The key of {name} is NOT the one saved earlier.\n\n"
                f"Saved:\n{old}\n\nNow ({ktype}):\n  {fp}\n\n"
                "This can mean that someone is intercepting the connection (your passwords "
                "would be stolen), or that the server was reinstalled / its keys were changed.\n\n"
                "Trust the NEW key? Choose No unless you know why it changed.",
                icon="warning", default="no", parent=self)
        if not self._ask_on_main(ask):
            raise Exception("Server host key was not trusted - connection stopped "
                            "(no password was sent).")
        if entry is not None:
            del hk[name]                           # replace the old key
        hk.add(name, ktype, key)
        hk.save(KNOWN_HOSTS_FILE)
        try:
            os.chmod(KNOWN_HOSTS_FILE, 0o600)
        except Exception:
            pass

    def _make_ssh(self):
        import paramiko
        use_key = self.auth_var.get() == "key"
        pkey = self._load_pkey() if use_key else None
        host = self.ssh_host_var.get().strip()
        port = int(self.ssh_port_var.get() or 22)
        user = self.ssh_user_var.get().strip()

        sock = socket.create_connection((host, port), timeout=15)
        t = paramiko.Transport(sock)
        t.window_size              = 64 * 1024 * 1024
        t.packetizer.REKEY_BYTES   = 2 ** 40
        t.packetizer.REKEY_PACKETS = 2 ** 40
        try:
            t.start_client(timeout=15)             # key exchange only - nothing secret sent yet
            self._verify_host_key(host, port, t.get_remote_server_key())
            if use_key:
                t.auth_publickey(user, pkey)
            else:
                t.auth_password(user, self.ssh_pass_var.get())
            if not t.is_authenticated():
                raise Exception("Authentication failed.")
        except Exception:
            try:
                t.close()
            except Exception:
                pass
            raise
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.RejectPolicy())
        client._transport = t
        return client

    # ── Share link ───────────────────────────────────────────────────────────

    def _on_share_toggle(self):
        if self.share_var.get():
            self.share_opts.grid()
        else:
            self.share_opts.grid_remove()
        self._min_h = 0
        self.after(10, self._fit_window)
        if self.remember_var.get():
            self._save_cfg()

    @staticmethod
    def _ssl_ctx(mode):
        import ssl
        if mode == "insecure":
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            return ctx
        if mode == "certifi":
            import certifi
            return ssl.create_default_context(cafile=certifi.where())
        return ssl.create_default_context()

    def _ocs_request(self, method, url, fields, user, app_pw, insecure=False):
        import urllib.request, urllib.parse, urllib.error, base64, ssl
        body = urllib.parse.urlencode(fields).encode() if fields else None
        cred = base64.b64encode(f"{user}:{app_pw}".encode()).decode()
        modes = ["insecure"] if insecure else ["default", "certifi"]
        raw, last_ssl = None, None
        for mode in modes:
            try:
                ctx = self._ssl_ctx(mode)
            except Exception:
                continue                     # e.g. certifi not installed
            req = urllib.request.Request(url + "?format=json", data=body, method=method)
            req.add_header("Authorization", "Basic " + cred)
            req.add_header("User-Agent",
                           "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                           "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 NCSenderz/1.0")
            req.add_header("OCS-APIRequest", "true")
            req.add_header("Accept", "application/json")
            if body:
                req.add_header("Content-Type", "application/x-www-form-urlencoded")
            try:
                with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
                    raw = r.read()
                break
            except urllib.error.HTTPError as e:
                raw_err = e.read() or b""
                msg = ""
                try:
                    msg = json.loads(raw_err)["ocs"]["meta"]["message"] or ""
                except Exception:
                    pass
                if not msg:
                    txt = raw_err.decode("utf-8", errors="replace")
                    m = re.search(r"<message>(.*?)</message>", txt, re.S)
                    if m:
                        msg = m.group(1).strip()
                    else:
                        msg = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", txt)).strip()[:200]
                log_line(f"HTTP {e.code} {method} {url}: {raw_err[:500]!r}")
                raise Exception(f"HTTP {e.code}" + (f": {msg}" if msg else " (no message from server)"))
            except urllib.error.URLError as e:
                if isinstance(e.reason, ssl.SSLError):
                    last_ssl = e.reason
                    continue
                raise
            except ssl.SSLError as e:
                last_ssl = e
                continue
        if raw is None:
            if last_ssl is not None:
                raise SSLVerifyError(str(last_ssl))
            raise Exception("Could not connect")
        j = json.loads(raw)
        meta = j["ocs"]["meta"]
        if meta.get("statuscode") not in (100, 200):
            raise Exception(meta.get("message") or f"status {meta.get('statuscode')}")
        return j["ocs"]["data"]

    def _revert_token(self, fix):
        if not fix.get("orig_token"):
            return
        try:
            self._ocs_request("PUT", f"{fix['api']}/{fix['id']}", {"token": fix["orig_token"]},
                              fix["user"], fix["app_pw"], insecure=fix["insecure"])
        except Exception as e:
            log_line(f"SHARE REVERT ERROR {e}")

    def _apply_token(self, fix, token):
        """Set + verify a custom token. Returns (url, None) or (None, error).
        On error the share is left on its original, working random token."""
        ins  = fix["insecure"]
        base = fix["orig_url"].rsplit("/", 1)[0]
        if token == fix["orig_token"]:
            return fix["orig_url"], None
        if self._check_link(f"{base}/{token}", ins) is True:
            return None, f"token '{token}' is already used by another share"
        try:
            self._ocs_request("PUT", f"{fix['api']}/{fix['id']}", {"token": token},
                              fix["user"], fix["app_pw"], insecure=ins)
            d2 = self._ocs_request("GET", f"{fix['api']}/{fix['id']}", None,
                                   fix["user"], fix["app_pw"], insecure=ins)
        except Exception as e:
            msg = str(e)
            if "403" in msg:
                msg += " (admin must enable 'Allow users to set custom share link tokens')"
            return None, f"the server rejected it: {msg}"
        if isinstance(d2, list):
            d2 = d2[0] if d2 else {}
        real_token = d2.get("token", "")
        if real_token != token:
            self._revert_token(fix)
            return None, f"the server did not save it (it kept '{real_token}')"
        real_url = d2.get("url") or f"{base}/{real_token}"
        if self._check_link(real_url, ins) is False:
            self._revert_token(fix)
            return None, "the link with this token does not open (404)"
        return real_url, None

    def _check_link(self, url, insecure=False):
        """True = link opens, False = 404/410 (dead link), None = could not tell."""
        import urllib.request, urllib.error, ssl
        for mode in (["insecure"] if insecure else ["default", "certifi"]):
            try:
                ctx = self._ssl_ctx(mode)
            except Exception:
                continue
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 NCSenderz/1.0"})
            try:
                with urllib.request.urlopen(req, timeout=20, context=ctx):
                    return True
            except urllib.error.HTTPError as e:
                return False if e.code in (404, 410) else None
            except urllib.error.URLError as e:
                if isinstance(e.reason, ssl.SSLError):
                    continue
                return None
            except Exception:
                return None
        return None

    def _create_share_links(self, cfg):
        """Create public links for the uploaded top-level items. Returns (links, notes)."""
        import datetime
        links, notes, failed, ssl_failed = [], [], [], False
        self._token_fix = None
        insecure = cfg.get("insecure", False)
        api   = cfg["url"].rstrip("/") + "/ocs/v2.php/apps/files_sharing/api/v1/shares"
        items = cfg["items"]
        single = len(cfg.get("all_items", items)) == 1
        for name in items:
            path = "/" + (cfg["remote"] + "/" if cfg["remote"] else "") + name
            fields = {"path": path, "shareType": 3, "permissions": 1}
            if cfg["password"]:
                fields["password"] = cfg["password"]
            if cfg["days"]:
                fields["expireDate"] = (datetime.date.today() +
                                        datetime.timedelta(days=cfg["days"])).strftime("%Y-%m-%d")
            if cfg["label"]:
                fields["label"] = cfg["label"]
            try:
                data = self._ocs_request("POST", api, fields, cfg["user"], cfg["app_pw"],
                                         insecure=insecure)
            except SSLVerifyError as e:
                notes.append(f"Share link for {name}: SSL certificate check failed ({e})")
                log_line(f"SHARE SSL ERROR {name}: {e}")
                failed.append(name)
                ssl_failed = True
                continue
            except Exception as e:
                note = f"Share link for {name} failed: {e}"
                if "HTTP 403" in str(e):
                    note += (" | Hint: the server may require a password on public links "
                             "(fill 'Link password' and Try again), or public link sharing "
                             "is disabled for this user in Administration > Sharing.")
                notes.append(note)
                log_line(f"SHARE ERROR {name}: {e}")
                failed.append(name)
                continue
            url = data.get("url", "")
            if cfg["token"] and single:
                fix = {"name": name, "id": data["id"], "api": api,
                       "orig_token": data.get("token", ""), "orig_url": url,
                       "user": cfg["user"], "app_pw": cfg["app_pw"], "insecure": insecure}
                new_url, err = self._apply_token(fix, cfg["token"])
                if err:
                    fix["error"] = err
                    fix["last_token"] = cfg["token"]
                    self._token_fix = fix
                    log_line(f"SHARE TOKEN ERROR {cfg['token']}: {err}")
                else:
                    url = new_url
            links.append((name, url))
        if cfg["token"] and not single:
            notes.append("Custom token ignored (several items shared).")
        return links, notes, failed, ssl_failed

    def _copy_text(self, text):
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.update()
            self._set_status("✓ Link copied to clipboard.", SUCCESS)
        except Exception:
            pass

    def _show_links(self, links):
        win = tk.Toplevel(self)
        win.title("Share link")
        win.configure(bg=BG)
        win.transient(self)
        tk.Label(win, text="🔗  PUBLIC SHARE LINK" + ("S" if len(links) > 1 else ""),
                 font=FONT_LG, bg=BG, fg=ACCENT).pack(anchor="w", padx=16, pady=(14, 6))
        for name, url in links:
            row = tk.Frame(win, bg=BG2)
            row.pack(fill="x", padx=16, pady=3)
            tk.Label(row, text=name, font=FONT_SM, bg=BG2, fg=FG2, anchor="w").pack(
                fill="x", padx=10, pady=(6, 0))
            line = tk.Frame(row, bg=BG2)
            line.pack(fill="x", padx=10, pady=(2, 8))
            var = tk.StringVar(value=url)
            tk.Entry(line, textvariable=var, font=FONT, bg=BG3, fg=FG,
                     readonlybackground=BG3, insertbackground=FG, relief="flat",
                     bd=4, width=58, state="readonly").pack(side="left", fill="x", expand=True)
            tk.Button(line, text="Copy", font=FONT_SM, bg=BG3, fg=FG,
                      activebackground=ACCENT, activeforeground="white",
                      relief="flat", bd=0, padx=10, pady=4, cursor="hand2",
                      command=lambda u=url: self._copy_text(u)).pack(side="left", padx=(6, 0))
        btns = tk.Frame(win, bg=BG)
        btns.pack(fill="x", padx=16, pady=(8, 14))
        if len(links) > 1:
            tk.Button(btns, text="Copy all", font=FONT, bg=BG3, fg=FG,
                      activebackground=ACCENT, activeforeground="white",
                      relief="flat", bd=0, padx=14, pady=5, cursor="hand2",
                      command=lambda: self._copy_text("\n".join(u for _, u in links))
                      ).pack(side="left")
        tk.Button(btns, text="Close", font=FONT, bg=ACCENT, fg="white",
                  activebackground=ACCENT2, activeforeground="white",
                  relief="flat", bd=0, padx=14, pady=5, cursor="hand2",
                  command=win.destroy).pack(side="right")
        win.update_idletasks()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        win.geometry(f"+{(sw - w) // 2}+{(sh - h) // 2}")

    def _tmp_root(self):
        return self.tmp_var.get().strip().rstrip("/") or "/tmp"

    def _remote_free_bytes(self, ssh, path):
        try:
            out, _, _ = self._ssh_run(ssh, f"df -Pk '{q(path)}' | tail -1", timeout=15)
            return int(out.split()[3]) * 1024
        except Exception:
            return None

    def _ssh_run(self, ssh, cmd, timeout=60):
        _, stdout, stderr = ssh.exec_command(cmd, timeout=timeout)
        code = stdout.channel.recv_exit_status()
        return stdout.read().decode(errors="replace"), stderr.read().decode(errors="replace"), code

    def _sudo_run(self, ssh, cmd, timeout=120):
        sudo_pass        = self.sudo_pass_var.get()
        chan             = ssh.get_transport().open_session()
        self._active_chan = chan
        chan.get_pty()
        chan.exec_command(cmd)

        buf        = b""
        pwd_sent   = False
        t_prompt   = time.time() + 8
        t_deadline = time.time() + timeout

        while True:
            if self.cancel_flag.is_set():
                try: chan.close()
                except Exception: pass
                self._active_chan = None
                return buf.decode(errors="replace"), "cancelled", -1

            if time.time() > t_deadline:
                try: chan.close()
                except Exception: pass
                self._active_chan = None
                return buf.decode(errors="replace"), "timeout", 1

            if chan.recv_ready():
                chunk = chan.recv(65536)
                buf  += chunk
                if not pwd_sent and (b"password" in buf.lower() or
                                     (b": " in buf and len(buf) < 400)):
                    chan.send(sudo_pass + "\n")
                    pwd_sent = True
                    buf = b""
            else:
                if not pwd_sent and time.time() > t_prompt:
                    pwd_sent = True
                if chan.exit_status_ready():
                    while chan.recv_ready():
                        buf += chan.recv(65536)
                    break
                time.sleep(0.05)

        code = chan.recv_exit_status()
        try: chan.close()
        except Exception: pass
        self._active_chan = None
        return buf.decode(errors="replace"), "", code

    # ── Connection test ──────────────────────────────────────────────────────

    def _https_url(self):
        """Nextcloud URL for HTTPS sending; None (with a message) if something is missing."""
        url = self.nc_url_var.get().strip()
        if not url or not self.nc_user_var.get().strip() or not self.nc_app_pass_var.get():
            messagebox.showwarning("HTTPS", "Enter the Nextcloud URL, NC User and an NC app password "
                                            "(NC Settings → Security).")
            return None
        if url.lower().startswith("http://"):
            messagebox.showwarning("HTTPS", "The Nextcloud URL must start with https:// - otherwise "
                                            "your password would travel unencrypted.")
            return None
        if not url.lower().startswith("https://"):
            url = "https://" + url
        return url.rstrip("/")

    def _do_test_https(self, url, user, app_pw):
        try:
            free = HttpsSender(url, user, app_pw, self._ssl_ctx, self.cancel_flag,
                               lambda *a, **k: None, lambda *a, **k: None, log_line).connect()
            extra = f" Free quota: {human_size(free)}." if free is not None else ""
            self.after(0, lambda: self._set_status(f"✓ HTTPS OK, login correct.{extra}", SUCCESS))
            self._save_cfg()
        except Exception as e:
            self.after(0, lambda m=str(e): self._set_status(f"HTTPS error: {m}", ERROR))

    def _test_connection(self):
        if self._https():
            url = self._https_url()
            if url:
                self.cancel_flag.clear()
                self._set_status("Testing HTTPS connection…", FG2)
                threading.Thread(target=self._do_test_https, daemon=True, args=(
                    url, self.nc_user_var.get().strip(), self.nc_app_pass_var.get())).start()
            return
        self._set_status("Testing connection…", FG2)
        threading.Thread(target=self._do_test, daemon=True).start()

    def _do_test(self):
        try:
            ssh = self._make_ssh()
            out, _, _ = self._ssh_run(ssh, "echo PING", timeout=10)
            if "PING" not in out:
                self.after(0, lambda: self._set_status(
                    f"Unexpected SSH response: {out[:60]}", WARNING))
                ssh.close(); return
            if self.sudo_pass_var.get():
                out2, _, _ = self._sudo_run(ssh, "sudo -k echo SUDO_OK", timeout=15)
                ssh.close()
                if "SUDO_OK" in out2:
                    self.after(0, lambda: self._set_status(
                        "✓ SSH OK  |  ✓ sudo password correct.", SUCCESS))
                else:
                    self.after(0, lambda: self._set_status(
                        "✓ SSH OK  |  ✗ sudo password incorrect!", ERROR))
            else:
                ssh.close()
                self.after(0, lambda: self._set_status(
                    "✓ SSH OK. (sudo password not provided)", SUCCESS))
            self._save_cfg()
        except Exception as e:
            msg = str(e)
            self.after(0, lambda m=msg: self._set_status(f"SSH Error: {m}", ERROR))

    # ── File picking ─────────────────────────────────────────────────────────

    def _pick_files(self):
        paths = filedialog.askopenfilenames(title="Select files")
        if paths:
            self._add_paths(list(paths))

    def _pick_dir(self):
        path = filedialog.askdirectory(title="Select folder")
        if path:
            self._add_paths([path])

    def _set_paths(self, paths):
        self.selected_paths = []
        self._add_paths(paths)

    def _add_paths(self, paths):
        known = {os.path.normcase(os.path.normpath(p)) for p in self.selected_paths}
        for p in paths:
            n = os.path.normpath(p)
            if os.path.exists(n) and os.path.normcase(n) not in known:
                self.selected_paths.append(n)
                known.add(os.path.normcase(n))
        self._refresh_paths()

    def _refresh_paths(self):
        self.file_list.delete(0, "end")
        for p in self.selected_paths:
            self.file_list.insert("end", p)
        n = len(self.selected_paths)
        self.local_var.set("" if n == 0 else (self.selected_paths[0] if n == 1 else f"{n} items"))

    def _clear_paths(self):
        self.selected_paths = []
        self._refresh_paths()

    def _setup_dnd(self):
        if not DND_OK:
            return
        try:
            for w in (self, self.file_list):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._on_drop)
        except Exception:
            pass

    def _on_drop(self, event):
        if str(self.btn_send["state"]) == "disabled":
            return event.action       # ignore drops during upload
        self._add_paths(list(self.tk.splitlist(event.data)))
        return event.action

    def _collect_files(self):
        result = []
        for p in self.selected_paths:
            p = os.path.normpath(p)
            if os.path.isdir(p):
                parent = os.path.dirname(p)
                for root, dirs, files in os.walk(p):
                    dirs.sort()
                    for fname in sorted(files):
                        full = os.path.join(root, fname)
                        rel  = os.path.relpath(full, parent).replace("\\", "/")
                        result.append((full, rel))
            elif os.path.isfile(p):
                result.append((p, os.path.basename(p)))
        return result

    # ── Cleanup ──────────────────────────────────────────────────────────────

    def _start_cleanup(self):
        if not self.ssh_host_var.get().strip():
            messagebox.showwarning("Missing host", "Enter the SSH server address.")
            return
        if self.auth_var.get() == "key" and not self.key_path_var.get().strip():
            messagebox.showwarning("Missing key", "Select the private key file.")
            return
        if not self.sudo_pass_var.get():
            messagebox.showwarning("Missing sudo password", "Enter the sudo password.")
            return
        self.btn_cleanup.configure(state="disabled")
        self.btn_send.configure(state="disabled")
        self._set_status("Cleaning tmp on server…", WARNING)
        threading.Thread(target=self._do_cleanup, daemon=True).start()

    def _do_cleanup(self):
        try:
            ssh = self._make_ssh()
            root = self._tmp_root()
            out, _, _ = self._ssh_run(
                ssh, f"ls '{q(root)}'/.nc_upload_* 2>/dev/null && echo EXISTS || echo EMPTY",
                timeout=10)
            if "EMPTY" in out:
                ssh.close()
                self.after(0, lambda: self._set_status("Tmp folder is already empty.", SUCCESS))
                self.after(0, self._reset_buttons)
                return
            _, err, code = self._ssh_run(
                ssh, f"rm -rf '{q(root)}'/.nc_upload_*", timeout=60)
            ssh.close()
            if code == 0:
                self.after(0, lambda: self._set_status("✓ Tmp folder cleaned.", SUCCESS))
            else:
                self.after(0, lambda e=err: self._set_status(
                    f"Cleanup error: {e[:100]}", ERROR))
        except Exception as e:
            msg = str(e)
            self.after(0, lambda m=msg: self._set_status(f"SSH Error: {m}", ERROR))
        finally:
            self.after(0, self._reset_buttons)

    # ── Upload ───────────────────────────────────────────────────────────────

    def _sftp_form_ok(self):
        if not self.ssh_host_var.get().strip():
            messagebox.showwarning("Missing host", "Enter the SSH server address.")
            return False
        if self.auth_var.get() == "key" and not self.key_path_var.get().strip():
            messagebox.showwarning("Missing key", "Select the private key file.")
            return False
        if not self.nc_user_var.get().strip():
            messagebox.showwarning("Missing NC user", "Enter the Nextcloud username.")
            return False
        if not self.sudo_pass_var.get():
            messagebox.showwarning("Missing sudo password",
                                   "sudo password is required for mv/chown on the server.")
            return False
        return True

    def _start_upload(self):
        if not self.selected_paths:
            messagebox.showwarning("No files", "Select a file or folder.")
            return
        https_url = None
        if self._https():
            https_url = self._https_url()
            if not https_url:
                return
            for p in self.selected_paths:
                synced = in_synced_folder(p)
                if synced and not messagebox.askyesno(
                        "Folder of the official client",
                        f"{p}\n\nis inside a folder synced by the official Nextcloud client:\n{synced}"
                        "\n\nThat client may send the same file at the same time and damage it. Better "
                        "copy the file somewhere else (e.g. the Desktop) and send it from there.\n\n"
                        "Send anyway?", icon="warning", default="no"):
                    return
                if synced:
                    break
        elif not self._sftp_form_ok():
            return
        self._share_cfg = None
        self._share_acc = []
        self._share_pending = []
        self.btn_retry_share.configure(state="disabled")
        if self.share_var.get():
            url    = self.nc_url_var.get().strip()
            app_pw = self.nc_app_pass_var.get()
            if not url or not app_pw:
                messagebox.showwarning("Share link",
                                       "Enter the Nextcloud URL and an app password, "
                                       "or untick 'Create public share link'.")
                return
            if not url.lower().startswith("http"):
                url = "https://" + url
            token = self.share_token_var.get().strip()
            if token and not re.fullmatch(r"[A-Za-z0-9-]{1,32}", token):
                messagebox.showwarning("Share link",
                                       "Custom token: only letters, digits and '-', max 32 characters.")
                return
            days = 0
            days_s = self.share_days_var.get().strip()
            if days_s:
                try:
                    days = int(days_s)
                    if days < 1:
                        raise ValueError
                except ValueError:
                    messagebox.showwarning("Share link", "'Expires in days' must be a positive number.")
                    return
            items = []
            for pth in self.selected_paths:
                nm = os.path.basename(os.path.normpath(pth))
                if nm and nm not in items:
                    items.append(nm)
            self._share_cfg = {
                "url": url, "user": self.nc_user_var.get().strip(), "app_pw": app_pw,
                "remote": self.remote_var.get().strip("/"), "items": items,
                "all_items": list(items),
                "token": token, "password": self.share_pw_var.get(),
                "days": days, "label": self.share_label_var.get().strip(),
            }
        self.cancel_flag.clear()
        self.btn_send.configure(state="disabled")
        self.btn_cancel.configure(state="normal")
        self.btn_cleanup.configure(state="disabled")
        self.progress_var.set(0)
        self.speed_var.set("")
        self._save_cfg()
        for b in self.mode_btns:
            b.configure(state="disabled")
        if https_url:
            threading.Thread(target=self._do_upload_https, daemon=True, args=(
                https_url, self.nc_user_var.get().strip(), self.nc_app_pass_var.get(),
                self.remote_var.get().replace("\\", "/").strip("/ "))).start()
        else:
            threading.Thread(target=self._do_upload, daemon=True).start()

    def _cancel(self):
        self.cancel_flag.set()
        self._set_status("Cancelling…", WARNING)
        chan = getattr(self, "_active_chan", None)
        if chan:
            try: chan.close()
            except Exception: pass

    def _dest_base(self):
        data   = self.nc_data_var.get().rstrip("/")
        nc_usr = self.nc_user_var.get().strip()
        remote = self.remote_var.get().strip("/")
        base   = f"{data}/{nc_usr}/files"
        return f"{base}/{remote}" if remote else base

    def _do_upload(self):
        all_files = self._collect_files()
        if not all_files:
            self.after(0, lambda: self._set_status("No files found to send.", WARNING))
            self.after(0, self._reset_buttons)
            return

        total        = len(all_files)
        errors       = []
        total_bytes  = sum(os.path.getsize(f) for f, _ in all_files)
        sent_bytes   = [0]
        dest_base    = self._dest_base()

        # ── Connect SSH ──
        try:
            ssh = self._make_ssh()
        except Exception as e:
            self.after(0, lambda m=str(e): self._set_status(f"SSH connect error: {m}", ERROR))
            self.after(0, self._reset_buttons)
            return

        # tmp in /tmp – same filesystem as NC data → sudo mv = instant kernel rename
        tmp_tag  = secrets.token_hex(8)
        tmp_root = self._tmp_root()
        tmp_base = f"{tmp_root}/.nc_upload_{tmp_tag}"
        _, err_mk, code_mk = self._ssh_run(
            ssh, f"mkdir -p '{q(tmp_base)}' && chmod 700 '{q(tmp_base)}'", timeout=15)
        if code_mk != 0:
            self.after(0, lambda e=err_mk: self._set_status(
                f"Cannot create tmp dir: {e[:120]}", ERROR))
            try: ssh.close()
            except Exception: pass
            self.after(0, self._reset_buttons)
            return

        # ── Pre-flight: enough free space in the temp dir? ──
        free = self._remote_free_bytes(ssh, tmp_base)
        log_line(f"START files={total} bytes={total_bytes} tmp={tmp_base} "
                 f"free={free if free is not None else 'unknown'}")
        if free is not None and free < total_bytes + 64 * 1024 * 1024:
            msg = (f"Not enough free space in {tmp_root}: need {human_size(total_bytes)}, "
                   f"free {human_size(free)}. Change 'Server temp dir' to a bigger disk.")
            log_line("ABORT " + msg)
            self._ssh_run(ssh, f"rm -rf '{q(tmp_base)}'", timeout=30)
            try: ssh.close()
            except Exception: pass
            self.after(0, lambda m=msg: self._set_status(m, ERROR))
            self.after(0, self._reset_buttons)
            return

        # ── Phase 1: SFTP upload to temp dir ──
        tmp_map      = {}
        ok_sftp      = []
        t_start      = time.time()
        speed_window = []

        for i, (local_path, rel_path) in enumerate(all_files):
            if self.cancel_flag.is_set():
                break

            fname    = os.path.basename(local_path)
            tmp_name = secrets.token_hex(8) + "_" + fname.replace("/", "_")
            tmp_path = f"{tmp_base}/{tmp_name}"
            tmp_map[rel_path] = tmp_path

            file_size = os.path.getsize(local_path)
            file_sent = [0]
            last_ui   = [0.0]

            def make_callback(file_idx, file_total_bytes):
                def callback(transferred, total_f):
                    if self.cancel_flag.is_set():
                        return
                    delta = transferred - file_sent[0]
                    if delta > 0:
                        file_sent[0]   = transferred
                        sent_bytes[0] += delta

                    now = time.time()
                    if now - last_ui[0] < 0.2 and transferred < total_f:
                        return
                    last_ui[0] = now

                    speed_window.append((now, sent_bytes[0]))
                    speed_window[:] = [(t2, b) for t2, b in speed_window if now - t2 <= 3.0]
                    if len(speed_window) >= 2:
                        dt    = speed_window[-1][0] - speed_window[0][0]
                        db    = speed_window[-1][1] - speed_window[0][1]
                        speed = db / dt if dt > 0.001 else 0
                    else:
                        speed = sent_bytes[0] / max(now - t_start, 0.01)

                    pct  = min(sent_bytes[0] / max(total_bytes, 1) * 100, 100)
                    sp_s = f"{human_size(speed)}/s" if speed > 0 else "..."
                    rem  = total_bytes - sent_bytes[0]
                    eta  = int(rem / speed) if speed > 100 else 0
                    if eta >= 3600:   eta_s = f"{eta//3600}h {(eta%3600)//60}m"
                    elif eta >= 60:   eta_s = f"{eta//60}m {eta%60}s"
                    elif eta > 0:     eta_s = f"{eta}s"
                    else:             eta_s = "-"

                    label = (f"[{file_idx+1}/{total}] {fname}  "
                             f"{int(pct)}%  "
                             f"{human_size(sent_bytes[0])}/{human_size(total_bytes)}")
                    info = f"{sp_s}  ETA {eta_s}"
                    self.after(0, lambda p=pct:    self.progress_var.set(p))
                    self.after(0, lambda s=label:  self._set_status(s, FG2))
                    self.after(0, lambda v=info:   self.speed_var.set(v))
                return callback

            # Fresh SFTP session per file – fixes Bad message / Socket closed on folders
            try:
                sftp = ssh.open_sftp()
                sftp.put(local_path, tmp_path, callback=make_callback(i, file_size))
                sftp.close()
                if not self.cancel_flag.is_set():
                    ok_sftp.append(rel_path)
            except Exception as e:
                import traceback
                err_msg = (f"{fname}: {e} (failed after {human_size(file_sent[0])} "
                           f"of {human_size(file_size)})")
                free_now = self._remote_free_bytes(ssh, tmp_base)
                if free_now is not None:
                    err_msg += f", free in {tmp_root}: {human_size(free_now)}"
                log_line("UPLOAD ERROR " + err_msg + "\n" + traceback.format_exc())
                errors.append(err_msg)
                self.after(0, lambda m=err_msg: self._set_status(f"Upload error: {m}", ERROR))
                try:
                    sftp2 = ssh.open_sftp(); sftp2.remove(tmp_path); sftp2.close()
                except Exception:
                    pass

        if self.cancel_flag.is_set() or not ok_sftp:
            self._ssh_run(ssh, f"rm -rf '{q(tmp_base)}'", timeout=30)
            try: ssh.close()
            except Exception: pass
            self.after(0, lambda: self.speed_var.set(""))
            if self.cancel_flag.is_set():
                self.after(0, lambda: self._set_status("Cancelled.", WARNING))
                self.after(0, lambda: self.progress_var.set(0))
            else:
                all_err = " | ".join(errors[:3]) if errors else "Unknown SFTP error"
                self.after(0, lambda m=all_err: self._set_status(f"Upload failed: {m}  (log: ~/NCSender_upload.log)", ERROR))
            self.after(0, self._reset_buttons)
            return

        # ── Phase 2: sudo bash script – mkdir + mv + chown ──
        self.after(0, lambda: self.progress_var.set(100))
        self.after(0, lambda: self.speed_var.set(""))
        self.after(0, lambda n=len(ok_sftp): self._set_status(
            f"[1/3] Moving {n} file(s) to Nextcloud…", FG2))

        nc_user   = self.nc_user_var.get().strip()
        occ       = self.nc_occ_var.get().strip()
        remote    = self.remote_var.get().strip("/")
        scan_path = (f"--path=/{nc_user}/files/{remote}"
                     if remote else f"--path=/{nc_user}/files")

        script_lines = ["#!/bin/bash", "set -e"]
        for rel_path in ok_sftp:
            src     = tmp_map[rel_path]
            dst     = f"{dest_base}/{rel_path}"
            dst_dir = dst.rsplit("/", 1)[0]
            script_lines += [
                f"mkdir -p '{q(dst_dir)}'",
                f"chown www-data:www-data '{q(dst_dir)}'",
                f"mv '{q(src)}' '{q(dst)}'",
                f"chown www-data:www-data '{q(dst)}'",
                f"chmod 640 '{q(dst)}'",
            ]
        script_lines += [
            f"rm -rf '{q(tmp_base)}'",
            f"echo NC_MV_DONE",
        ]

        tag         = secrets.token_hex(6)
        script_path = f"/tmp/.nc_mv_{tag}.sh"
        script_body = "\n".join(script_lines) + "\n"

        try:
            sftp2 = ssh.open_sftp()
            with sftp2.open(script_path, "wb") as f:
                f.write(script_body.encode("utf-8"))
            sftp2.chmod(script_path, 0o700)
            sftp2.close()
        except Exception as e:
            self._ssh_run(ssh, f"rm -rf '{q(tmp_base)}'", timeout=30)
            try: ssh.close()
            except Exception: pass
            self.after(0, lambda m=str(e): self._set_status(f"Script write error: {m}", ERROR))
            self.after(0, self._reset_buttons)
            return

        out, err, code = self._sudo_run(
            ssh, f"sudo bash '{q(script_path)}'", timeout=600)
        self._ssh_run(ssh, f"rm -f '{q(script_path)}'", timeout=10)

        if self.cancel_flag.is_set():
            try: ssh.close()
            except Exception: pass
            self.after(0, lambda: self._set_status("Cancelled during server move.", WARNING))
            self.after(0, lambda: self.progress_var.set(0))
            self.after(0, self._reset_buttons)
            return

        if "NC_MV_DONE" not in out:
            err_detail = ((err or "") + (out or "")).strip()[-400:]
            errors.append(f"Server mv error: {err_detail}")
            log_line(f"MV ERROR {err_detail}")
            try: ssh.close()
            except Exception: pass
            self.after(0, lambda: self._finish(0, total, errors))
            return

        # ── Phase 3: files:scan ──
        self.after(0, lambda: self._set_status(
            f"[2/3] Registering files in Nextcloud DB (files:scan)…", FG2))

        out_scan, err_scan, code_scan = self._sudo_run(
            ssh,
            f"sudo -u www-data php '{q(occ)}' files:scan {scan_path} --quiet && echo NC_SCAN_DONE",
            timeout=600)

        try: ssh.close()
        except Exception: pass

        if self.cancel_flag.is_set():
            self.after(0, lambda: self._set_status("Cancelled during scan.", WARNING))
            self.after(0, lambda: self.progress_var.set(0))
            self.after(0, self._reset_buttons)
            return

        if "NC_SCAN_DONE" not in out_scan:
            errors.append(f"files:scan error: {(err_scan + out_scan).strip()[-200:]}")
            log_line(f"SCAN ERROR {(err_scan + out_scan).strip()[-500:]}")

        links, notes, failed, ssl_failed = [], [], [], False
        cfg = getattr(self, "_share_cfg", None)
        if cfg and "NC_SCAN_DONE" in out_scan:
            self.after(0, lambda: self._set_status("[3/3] Creating share link…", FG2))
            try:
                links, notes, failed, ssl_failed = self._create_share_links(cfg)
            except Exception as e:
                notes = [f"Share link failed: {e}"]
                failed = list(cfg["items"])
                log_line(f"SHARE ERROR {e}")
        elif cfg:
            notes = ["Share link skipped (files:scan did not finish)."]
        self.after(0, lambda n=len(ok_sftp), l=links, nt=notes, f=failed, sf=ssl_failed:
                   self._finish(n, total, errors, l, nt, f, sf))

    def _do_upload_https(self, url, user, app_pw, remote):
        try:
            self._https_upload(url, user, app_pw, remote)
        except UploadCancelled:
            self.after(0, lambda: self.speed_var.set(""))
            self.after(0, lambda: self.progress_var.set(0))
            self.after(0, lambda: self._set_status(
                "Cancelled. Parts of a big file already sent stay on the server for 24 h – "
                "SEND the same file again to continue.", WARNING))
            self.after(0, self._reset_buttons)
        except Exception as e:
            import traceback
            log_line("HTTPS ERROR " + traceback.format_exc())
            self.after(0, lambda: self.speed_var.set(""))
            self.after(0, lambda m=str(e): self._set_status(f"HTTPS error: {m}", ERROR))
            self.after(0, self._reset_buttons)

    def _https_upload(self, url, user, app_pw, remote):
        self.after(0, lambda: self._set_status("Connecting to Nextcloud…", FG2))
        all_files = self._collect_files()
        if not all_files:
            self.after(0, lambda: self._set_status("No files found to send.", WARNING))
            self.after(0, self._reset_buttons)
            return
        total       = len(all_files)
        total_bytes = sum(os.path.getsize(f) for f, _ in all_files)
        sent, cur   = [0], {"i": 0, "name": ""}
        window, last_ui = [], [0.0]

        def on_progress(delta, resumed=False):
            sent[0] += delta
            now = time.time()
            if resumed or delta < 0:
                window.clear()                        # do not count it as speed
            if now - last_ui[0] < 0.2 and sent[0] < total_bytes and delta >= 0:
                return
            last_ui[0] = now
            window.append((now, sent[0]))
            window[:] = [(t, b) for t, b in window if now - t <= 5.0]
            dt    = window[-1][0] - window[0][0]
            speed = (window[-1][1] - window[0][1]) / dt if dt > 0.5 else 0
            pct   = min(sent[0] / max(total_bytes, 1) * 100, 100)
            eta   = int((total_bytes - sent[0]) / speed) if speed > 100 else 0
            eta_s = (f"{eta // 3600}h {eta % 3600 // 60}m" if eta >= 3600 else
                     f"{eta // 60}m {eta % 60}s" if eta >= 60 else f"{eta}s" if eta else "-")
            label = (f"[{cur['i'] + 1}/{total}] {cur['name']}  {int(pct)}%  "
                     f"{human_size(sent[0])}/{human_size(total_bytes)}")
            info  = f"{human_size(speed)}/s  ETA {eta_s}" if speed else ""

            def ui():
                self._busy_bar(False)
                self.progress_var.set(pct)
                self._set_status(label, FG2)
                self.speed_var.set(info)
            self.after(0, ui)

        def on_status(msg, busy=False):
            def ui():
                self._busy_bar(busy)
                self.speed_var.set("")
                self._set_status(f"[{cur['i'] + 1}/{total}] {cur['name']}: {msg}", FG2)
            self.after(0, ui)

        sender = HttpsSender(url, user, app_pw, self._ssl_ctx, self.cancel_flag,
                             on_progress, on_status, log_line)
        free = sender.connect()
        log_line(f"HTTPS START files={total} bytes={total_bytes} to={url} /{remote}")
        if free is not None and free < total_bytes:
            raise Exception(f"not enough space in your Nextcloud quota: need {human_size(total_bytes)}, "
                            f"free {human_size(free)}")

        errors, ok, bad_items = [], 0, set()
        for i, (local, rel) in enumerate(all_files):
            if self.cancel_flag.is_set():
                raise UploadCancelled()
            cur["i"], cur["name"] = i, os.path.basename(local)
            before = sent[0]
            try:
                how = sender.send(local, f"{remote}/{rel}" if remote else rel)
                ok += 1
                log_line(f"HTTPS OK ({how}) /{remote}/{rel}")
            except UploadCancelled:
                raise
            except Exception as e:
                errors.append(f"{rel}: {e}")
                bad_items.add(rel.split("/", 1)[0])
                log_line(f"HTTPS FILE ERROR {rel}: {type(e).__name__}: {e}")
                sent[0] = before + os.path.getsize(local) if os.path.exists(local) else before
                if isinstance(e, NetFail) or (isinstance(e, HttpFail) and e.code in (401, 507)):
                    errors[-1] += " (stopped)"
                    bad_items |= {r.split("/", 1)[0] for _, r in all_files[i:]}
                    break                             # the next files would fail the same way

        links, notes, failed, ssl_failed = [], [], [], False
        cfg = getattr(self, "_share_cfg", None)
        if cfg:
            cfg["items"] = [n for n in cfg["items"] if n not in bad_items]   # only complete items
            if cfg["items"]:
                self.after(0, lambda: self._set_status("Creating share link…", FG2))
                try:
                    links, notes, failed, ssl_failed = self._create_share_links(cfg)
                except Exception as e:
                    notes, failed = [f"Share link failed: {e}"], list(cfg["items"])
                    log_line(f"SHARE ERROR {e}")
        self.after(0, lambda: self.progress_var.set(ok / total * 100))
        self.after(0, lambda: self._finish(ok, total, errors, links, notes, failed, ssl_failed))

    def _finish(self, ok, total, errors, links=None, notes=None, failed=None, ssl_failed=False):
        self.speed_var.set("")
        self._reset_buttons()
        self._share_acc = list(links or [])
        self._share_pending = list(failed or [])
        self.btn_retry_share.configure(state="normal" if self._share_pending else "disabled")
        extra = ""
        if links:
            self._copy_quiet(links[0][1])
            extra = "  🔗 Link copied to clipboard."
        if notes:
            extra += "  ⚠ " + " | ".join(notes)
        if errors:
            self._set_status(
                f"⚠ {ok}/{total} sent. Error: {' | '.join(errors[:2])}{extra}", WARNING)
        else:
            self._set_status(f"✓ Done! Sent {ok} file(s). Nextcloud updated.{extra}",
                             WARNING if notes else SUCCESS)
        fix = getattr(self, "_token_fix", None)
        if fix and links:
            self._token_dialog(fix, links)
        elif links:
            self._show_links(links)
        if self._share_pending:
            self._retry_dialog(ssl_failed, notes)

    def _copy_quiet(self, text):
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.update()
        except Exception:
            pass

    # ── Browse existing share links ──────────────────────────────────────────

    def _nc_creds(self):
        url    = self.nc_url_var.get().strip()
        app_pw = self.nc_app_pass_var.get()
        user   = self.nc_user_var.get().strip()
        if not url or not app_pw or not user:
            if not self.share_var.get():
                self.share_var.set(True)
                self._on_share_toggle()
            messagebox.showwarning("Nextcloud",
                                   "Enter the Nextcloud URL, NC User and an NC app password first.")
            return None
        if not url.lower().startswith("http"):
            url = "https://" + url
        return {"api": url.rstrip("/") + "/ocs/v2.php/apps/files_sharing/api/v1/shares",
                "user": user, "app_pw": app_pw}

    def _browse_links(self):
        creds = self._nc_creds()
        if creds:
            self._open_links_browser(creds)

    # ── Nextcloud folder/file picker (WebDAV) ───────────────────────────────

    def _dav_list(self, creds, path, insecure=False):
        """List one folder via WebDAV. Returns [(name, is_dir, size)], folders first."""
        import urllib.request, urllib.parse, urllib.error, base64, ssl
        import xml.etree.ElementTree as ET
        base = creds["api"].split("/ocs/")[0]
        user = creds["user"]
        path = "/" + path.strip("/")
        root_prefix = f"/remote.php/dav/files/{user}"
        url = base + f"/remote.php/dav/files/{urllib.parse.quote(user)}" + urllib.parse.quote(path)
        body = (b'<?xml version="1.0"?><d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/>'
                b'<d:getcontentlength/></d:prop></d:propfind>')
        cred = base64.b64encode(f"{user}:{creds['app_pw']}".encode()).decode()
        raw, last_ssl = None, None
        for mode in (["insecure"] if insecure else ["default", "certifi"]):
            try:
                ctx = self._ssl_ctx(mode)
            except Exception:
                continue
            req = urllib.request.Request(url, data=body, method="PROPFIND")
            req.add_header("Authorization", "Basic " + cred)
            req.add_header("Depth", "1")
            req.add_header("Content-Type", "application/xml")
            req.add_header("User-Agent",
                           "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                           "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 NCSenderz/1.0")
            try:
                with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
                    raw = r.read()
                break
            except urllib.error.HTTPError as e:
                log_line(f"HTTP {e.code} PROPFIND {url}")
                raise Exception(f"HTTP {e.code}" + (" (folder not found)" if e.code == 404 else ""))
            except urllib.error.URLError as e:
                if isinstance(e.reason, ssl.SSLError):
                    last_ssl = e.reason
                    continue
                raise Exception(f"Could not connect: {e.reason}")
            except ssl.SSLError as e:
                last_ssl = e
                continue
        if raw is None:
            if last_ssl is not None:
                raise SSLVerifyError(str(last_ssl))
            raise Exception("Could not connect")
        ns = {"d": "DAV:"}
        out = []
        for resp in ET.fromstring(raw).findall("d:response", ns):
            href = urllib.parse.unquote(resp.findtext("d:href", "", ns))
            i = href.find(root_prefix)
            rel = href[i + len(root_prefix):] if i >= 0 else href
            rel = "/" + rel.strip("/")
            if rel == path or rel == "/" + path.strip("/"):
                continue                                   # the folder itself
            is_dir = resp.find(".//d:resourcetype/d:collection", ns) is not None
            try:
                size = int(resp.findtext(".//d:getcontentlength", "0", ns) or 0)
            except ValueError:
                size = 0
            out.append((rel.rstrip("/").rsplit("/", 1)[-1], is_dir, size))
        out.sort(key=lambda t: (not t[1], t[0].lower()))
        return out

    def _nc_picker(self, creds, start, folders_only, title, on_pick, parent=None):
        """Modal-ish list browser. on_pick(path, is_dir) is called with the choice."""
        win = tk.Toplevel(parent or self)
        win.title(title)
        win.configure(bg=BG)
        win.transient(parent or self)
        win.columnconfigure(0, weight=1)
        win.rowconfigure(2, weight=1)
        st = {"path": "/", "items": [], "insecure": False, "busy": False}
        path_var = tk.StringVar()
        tk.Label(win, text=("📁  CHOOSE A FOLDER" if folders_only else "📁  CHOOSE A FILE OR FOLDER"),
                 font=FONT_LG, bg=BG, fg=ACCENT).grid(row=0, column=0, sticky="w", padx=16, pady=(14, 4))
        top = tk.Frame(win, bg=BG)
        top.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))
        top.columnconfigure(1, weight=1)
        b_up = tk.Button(top, text="↑ Up", font=FONT_SM, bg=BG3, fg=FG, relief="flat", bd=0,
                         padx=10, pady=4, cursor="hand2")
        b_up.grid(row=0, column=0)
        tk.Label(top, textvariable=path_var, font=FONT, bg=BG3, fg=FG, anchor="w",
                 padx=8, pady=4).grid(row=0, column=1, sticky="ew", padx=(6, 0))
        lf = tk.Frame(win, bg=BG3)
        lf.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 6))
        lf.columnconfigure(0, weight=1)
        lf.rowconfigure(0, weight=1)
        lb = tk.Listbox(lf, font=FONT, bg=BG3, fg=FG, selectbackground=ACCENT,
                        selectforeground="white", relief="flat", bd=0, activestyle="none",
                        height=14, width=60, exportselection=False)
        lb.grid(row=0, column=0, sticky="nsew")
        sb = tk.Scrollbar(lf, command=lb.yview, bg=BG3)
        sb.grid(row=0, column=1, sticky="ns")
        lb.configure(yscrollcommand=sb.set)
        bot = tk.Frame(win, bg=BG)
        bot.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 14))
        bot.columnconfigure(0, weight=1)
        msg = tk.StringVar(value="")
        msg_lbl = tk.Label(bot, textvariable=msg, font=FONT_SM, bg=BG, fg=FG2, anchor="w",
                           justify="left", wraplength=380)
        msg_lbl.grid(row=0, column=0, sticky="ew")
        b_ok = tk.Button(bot, text=("Select this folder" if folders_only else "Select"), font=FONT,
                         bg=ACCENT, fg="white", activebackground=ACCENT2, activeforeground="white",
                         relief="flat", bd=0, padx=14, pady=5, cursor="hand2")
        b_ok.grid(row=0, column=1, padx=(8, 0))
        tk.Button(bot, text="Cancel", font=FONT, bg=BG3, fg=FG, relief="flat", bd=0, padx=14,
                  pady=5, cursor="hand2", command=win.destroy).grid(row=0, column=2, padx=(8, 0))

        def say(t, color=FG2):
            if win.winfo_exists():
                msg.set(t)
                msg_lbl.configure(fg=color)

        def fill(items):
            if not win.winfo_exists():
                return
            st["items"] = items
            st["busy"] = False
            lb.delete(0, "end")
            shown = [i for i in items if i[1] or not folders_only]
            st["items"] = shown
            for name, is_dir, size in shown:
                lb.insert("end", ("📁 " if is_dir else "📄 ") + name)
            path_var.set(st["path"])
            say("" if shown else "(empty)", FG2)

        def fail(err, ssl_err=False):
            if not win.winfo_exists():
                return
            st["busy"] = False
            if ssl_err:
                if messagebox.askyesno("SSL certificate",
                                       f"The server certificate could not be verified:\n{err[:200]}\n\n"
                                       "Ignore the SSL check for this window?", parent=win):
                    st["insecure"] = True
                    load(st["path"])
                    return
            say(f"⚠ {err}", ERROR)

        def load(path, fallback=True):
            if st["busy"]:
                return
            st["busy"] = True
            say("Loading…")

            def work():
                try:
                    items = self._dav_list(creds, path, st["insecure"])
                except SSLVerifyError as e:
                    self.after(0, lambda m=str(e): fail(m, True))
                    return
                except Exception as e:
                    if path != "/" and fallback and "404" in str(e):
                        st["busy"] = False
                        self.after(0, lambda: (st.update(path="/"), load("/", False)))
                        return
                    self.after(0, lambda m=str(e): fail(m))
                    return
                st["path"] = "/" + path.strip("/")
                self.after(0, lambda: fill(items))
            threading.Thread(target=work, daemon=True).start()

        def selected():
            sel = lb.curselection()
            return st["items"][sel[0]] if sel else None

        def enter(_=None):
            it = selected()
            if it and it[1]:
                load(st["path"].rstrip("/") + "/" + it[0])
            elif it and not folders_only:
                choose()

        def up(_=None):
            if st["path"] != "/":
                load(st["path"].rstrip("/").rsplit("/", 1)[0] or "/")

        def choose(_=None):
            it = selected()
            if folders_only:
                path = (st["path"].rstrip("/") + "/" + it[0]) if it and it[1] else st["path"]
                is_dir = True
            else:
                if not it:
                    say("Select a file or folder first.", WARNING)
                    return
                path, is_dir = st["path"].rstrip("/") + "/" + it[0], it[1]
            win.destroy()
            on_pick(path or "/", is_dir)

        b_up.configure(command=up)
        b_ok.configure(command=choose)
        lb.bind("<Double-1>", enter)
        lb.bind("<Return>", enter)
        lb.bind("<BackSpace>", up)
        win.update_idletasks()
        px, py = (parent or self).winfo_rootx(), (parent or self).winfo_rooty()
        win.geometry(f"+{px + 60}+{py + 60}")
        load("/" + start.strip("/") if start and start.strip("/") else "/")
        return win

    def _browse_target(self):
        creds = self._nc_creds()
        if not creds:
            return
        self._nc_picker(creds, self.remote_var.get(), True, "Target folder",
                        lambda path, is_dir: self.remote_var.set(path or "/"))

    def _fetch_public_links(self, creds, insecure=False):
        data = self._ocs_request("GET", creds["api"], None, creds["user"], creds["app_pw"],
                                 insecure=insecure)
        if isinstance(data, dict):
            data = [data]
        base = creds["api"].split("/ocs/")[0]
        rows = []
        for d in data or []:
            try:
                if int(d.get("share_type", -1)) != 3:        # 3 = public link
                    continue
            except (TypeError, ValueError):
                continue
            path = d.get("path") or d.get("file_target") or ""
            url  = d.get("url") or (f"{base}/s/{d['token']}" if d.get("token") else "")
            try:
                stime = int(d.get("stime") or 0)
            except (TypeError, ValueError):
                stime = 0
            rows.append({
                "path": path or "/",
                "dir": d.get("item_type") == "folder",
                "label": d.get("label") or "",
                "expires": (d.get("expiration") or "")[:10],
                "pw": bool(d.get("password") or d.get("share_with")),
                "url": url, "stime": stime, "id": d.get("id"),
                "token": d.get("token") or url.rstrip("/").rsplit("/", 1)[-1],
            })
        rows.sort(key=lambda r: r["stime"], reverse=True)
        return rows

    def _open_links_browser(self, creds):
        # everything fixed in pixels below is multiplied by the display scaling (100 % = 1.0)
        sc = max(1.0, float(self.tk.call("tk", "scaling")) / (96 / 72))
        win = tk.Toplevel(self)
        win.title("Share links")
        win.configure(bg=BG)
        win.transient(self)
        win.columnconfigure(0, weight=1)
        win.rowconfigure(2, weight=1)

        style = ttk.Style()
        style.configure("Links.Treeview", background=BG3, fieldbackground=BG3, foreground=FG,
                        rowheight=int(24 * sc), borderwidth=0, font=FONT_SM)
        style.map("Links.Treeview", background=[("selected", ACCENT)],
                  foreground=[("selected", "white")])
        style.configure("Links.Treeview.Heading", background=BG2, foreground=FG2,
                        font=("Consolas", 9, "bold"), relief="flat")
        style.map("Links.Treeview.Heading", background=[("active", BG3)])

        top = tk.Frame(win, bg=BG)
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 6))
        top.columnconfigure(1, weight=1)
        tk.Label(top, text="🔗  PUBLIC SHARE LINKS", font=FONT_LG, bg=BG, fg=ACCENT).grid(
            row=0, column=0, sticky="w")
        count_var = tk.StringVar(value="")
        tk.Label(top, textvariable=count_var, font=FONT_SM, bg=BG, fg=FG2).grid(
            row=0, column=1, sticky="w", padx=10)

        fr = tk.Frame(win, bg=BG)
        fr.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))
        fr.columnconfigure(1, weight=1)
        tk.Label(fr, text="Filter:", font=FONT_SM, bg=BG, fg=FG2).grid(row=0, column=0)
        flt = tk.StringVar()
        ent = tk.Entry(fr, textvariable=flt, font=FONT, bg=BG3, fg=FG,
                       insertbackground=FG, relief="flat", bd=4)
        ent.grid(row=0, column=1, sticky="ew", padx=(6, 6))
        btn_refresh = tk.Button(fr, text="↻ Refresh", font=FONT_SM, bg=BG3, fg=FG,
                                activebackground=ACCENT, activeforeground="white",
                                relief="flat", bd=0, padx=10, pady=4, cursor="hand2")
        btn_refresh.grid(row=0, column=2)

        tf = tk.Frame(win, bg=BG3)
        tf.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 6))
        tf.columnconfigure(0, weight=1)
        tf.rowconfigure(0, weight=1)
        cols = ("path", "label", "expires", "pw", "url")
        tree = ttk.Treeview(tf, columns=cols, show="headings", style="Links.Treeview",
                            selectmode="extended")
        for c, title, wd, anc in (("path", "Name / path", 260, "w"), ("label", "Label", 110, "w"),
                                  ("expires", "Expires", 108, "w"), ("pw", "🔒", 34, "center"),
                                  ("url", "Link", 300, "w")):
            tree.heading(c, text=title)
            tree.column(c, width=int(wd * sc), anchor=anc, stretch=(c in ("path", "url")))
        tree.grid(row=0, column=0, sticky="nsew")
        sb = tk.Scrollbar(tf, command=tree.yview, bg=BG3)
        sb.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=sb.set)

        bottom = tk.Frame(win, bg=BG)
        bottom.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 14))
        bottom.columnconfigure(0, weight=1)
        msg = tk.StringVar(value="")
        msg_lbl = tk.Label(bottom, textvariable=msg, font=FONT_SM, bg=BG, fg=FG2,
                           anchor="w", justify="left", wraplength=900)
        msg_lbl.grid(row=0, column=0, columnspan=6, sticky="ew", pady=(0, 6))

        def mkbtn(text, col, bg=BG3, fg=FG, active=ACCENT):
            b = tk.Button(bottom, text=text, font=FONT, bg=bg, fg=fg, activebackground=active,
                          activeforeground="white", relief="flat", bd=0, padx=14, pady=5,
                          cursor="hand2")
            b.grid(row=1, column=col, padx=(0 if col == 0 else 8, 0), sticky="w" if col == 0 else "e")
            return b
        b_new = mkbtn("➕ Share file/folder…", 0)
        b_copy = mkbtn("Copy link", 1, ACCENT, "white", ACCENT2)
        b_edit = mkbtn("✎ Edit link", 2)
        b_del = mkbtn("🗑 Delete link", 3, BG3, ERROR, ERROR)
        mkbtn("Close", 4).configure(command=win.destroy)
        bottom.columnconfigure(0, weight=1)

        state = {"rows": [], "sort": ("stime", True), "urls": {}, "ids": {}, "byiid": {}}

        def say(text, color=FG2):
            if win.winfo_exists():
                msg.set(text)
                msg_lbl.configure(fg=color)

        def refill():
            needle = flt.get().strip().lower()
            tree.delete(*tree.get_children())
            state["urls"] = {}
            state["ids"] = {}
            state["byiid"] = {}
            key, desc = state["sort"]
            rows = sorted(state["rows"], key=lambda r: (str(r.get(key, "")).lower()
                                                        if key != "stime" else r["stime"]),
                          reverse=desc)
            shown = 0
            for i, r in enumerate(rows):
                hay = f"{r['path']} {r['label']} {r['url']}".lower()
                if needle and needle not in hay:
                    continue
                iid = str(i)
                tree.insert("", "end", iid=iid, values=(
                    ("📁 " if r["dir"] else "📄 ") + r["path"], r["label"], r["expires"],
                    "🔒" if r["pw"] else "", r["url"]))
                state["urls"][iid] = r["url"]
                state["ids"][iid] = r.get("id")
                state["byiid"][iid] = r
                shown += 1
            count_var.set(f"{shown} of {len(state['rows'])} link(s)")

        def sort_by(col):
            key = {"path": "path", "label": "label", "expires": "expires", "pw": "pw",
                   "url": "url"}[col]
            desc = (not state["sort"][1]) if state["sort"][0] == key else False
            state["sort"] = (key, desc)
            refill()

        for c in cols:
            tree.heading(c, command=lambda c=c: sort_by(c))

        def copy_selected(_=None):
            urls = [state["urls"][i] for i in tree.selection() if state["urls"].get(i)]
            if not urls:
                say("Select a link first.", WARNING)
                return
            self._copy_quiet("\n".join(urls))
            say(f"✓ Copied {len(urls)} link(s) to clipboard.", SUCCESS)

        def delete_selected(_=None):
            sel = [i for i in tree.selection() if state["ids"].get(i)]
            if not sel:
                say("Select a link to delete first.", WARNING)
                return
            names = [tree.set(i, "path").lstrip("📁📄 ") for i in sel]
            shown = "\n".join(names[:8]) + (f"\n… and {len(names) - 8} more" if len(names) > 8 else "")
            if not messagebox.askyesno(
                    "Delete share link",
                    f"Stop sharing {len(sel)} link(s)?\n\n{shown}\n\n"
                    "The files stay on the server; only the public link stops working "
                    "and cannot be restored.", icon="warning", parent=win):
                return
            ids = [state["ids"][i] for i in sel]
            b_del.configure(state="disabled")
            say("Deleting…")

            def work():
                done, errs, ssl_err = [], [], None
                for sid in ids:
                    try:
                        self._ocs_request("DELETE", f"{creds['api']}/{sid}", None,
                                          creds["user"], creds["app_pw"],
                                          insecure=state.get("insecure", False))
                        done.append(sid)
                    except SSLVerifyError as e:
                        ssl_err = str(e)
                        break
                    except Exception as e:
                        errs.append(str(e))
                self.after(0, lambda: deleted(done, errs, ssl_err))
            threading.Thread(target=work, daemon=True).start()

        def deleted(done, errs, ssl_err):
            if not win.winfo_exists():
                return
            b_del.configure(state="normal")
            state["rows"] = [r for r in state["rows"] if r.get("id") not in done]
            refill()
            if ssl_err:
                say(f"⚠ SSL certificate check failed: {ssl_err[:150]}", ERROR)
            elif errs:
                say(f"✓ Deleted {len(done)}, ⚠ failed {len(errs)}: {errs[0]}", ERROR)
            else:
                say(f"✓ Deleted {len(done)} link(s).", SUCCESS)

        def edit_selected(_=None):
            sel = [i for i in tree.selection() if state["byiid"].get(i)]
            if len(sel) != 1:
                say("Select exactly one link to edit.", WARNING)
                return
            self._edit_link_dialog(win, creds, state["byiid"][sel[0]], state.get("insecure", False),
                                   lambda t, c=FG2: (state.update(flash=(t, c)), load(state.get("insecure", False))))

        def share_new():
            def picked(path, is_dir):
                self._new_share_dialog(win, creds, path, is_dir, state.get("insecure", False),
                                       lambda t, c=FG2: (state.update(flash=(t, c)), load(state.get("insecure", False))))
            self._nc_picker(creds, "/", False, "Share file or folder", picked, parent=win)

        def loaded(rows):
            if not win.winfo_exists():
                return
            state["rows"] = rows
            btn_refresh.configure(state="normal")
            refill()
            flash = state.pop("flash", None)
            if flash:
                say(*flash)
            else:
                say("Select a link and click 'Copy link' (or double-click it)." if rows
                    else "No public links found for this user.", FG2)

        def failed(err):
            if not win.winfo_exists():
                return
            btn_refresh.configure(state="normal")
            say(f"⚠ {err}", ERROR)

        def ssl_failed(err):
            if not win.winfo_exists():
                return
            btn_refresh.configure(state="normal")
            if messagebox.askyesno("SSL certificate",
                                   "The server certificate could not be verified:\n"
                                   f"{err[:200]}\n\nIgnore the SSL check for this one request?",
                                   parent=win):
                state["insecure"] = True
                load(True)
            else:
                say("⚠ SSL certificate check failed.", ERROR)

        def load(insecure=False):
            say("Loading links from Nextcloud…")
            btn_refresh.configure(state="disabled")

            def work():
                try:
                    rows = self._fetch_public_links(creds, insecure)
                except SSLVerifyError as e:
                    self.after(0, lambda m=str(e): ssl_failed(m))
                    return
                except Exception as e:
                    self.after(0, lambda m=str(e): failed(m))
                    return
                self.after(0, lambda: loaded(rows))
            threading.Thread(target=work, daemon=True).start()

        flt.trace_add("write", lambda *a: refill())
        btn_refresh.configure(command=lambda: load())
        b_copy.configure(command=copy_selected)
        b_del.configure(command=delete_selected)
        b_edit.configure(command=edit_selected)
        b_new.configure(command=share_new)
        tree.bind("<Delete>", delete_selected)
        tree.bind("<Double-1>", copy_selected)
        tree.bind("<Return>", copy_selected)
        win.bind("<Control-c>", copy_selected)

        win.update_idletasks()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        ww = min(max(int(960 * sc), win.winfo_reqwidth() + 20), sw - 40)
        wh = min(int(470 * sc), sh - 80)
        win.minsize(min(int(820 * sc), ww), int(300 * sc))
        win.geometry(f"{ww}x{wh}+{(sw - ww) // 2}+{(sh - wh) // 2}")
        ent.focus_set()
        load()

    def _form_dialog(self, parent, title, heading, fields, ok_text, on_ok):
        """Small form. fields = [(key, label, initial)]; on_ok(values) returns an error text or None."""
        win = tk.Toplevel(parent)
        win.title(title)
        win.configure(bg=BG)
        win.transient(parent)
        tk.Label(win, text=heading, font=FONT_LG, bg=BG, fg=ACCENT, anchor="w",
                 wraplength=460, justify="left").grid(row=0, column=0, columnspan=2, sticky="w",
                                                      padx=16, pady=(14, 8))
        vars_, extra = {}, {}
        for r, (key, label, init) in enumerate(fields, start=1):
            if key == "rm_pw":
                v = tk.BooleanVar(value=False)
                tk.Checkbutton(win, text=label, variable=v, font=FONT_SM, bg=BG, fg=FG2,
                               selectcolor=BG3, activebackground=BG, activeforeground=FG,
                               bd=0, highlightthickness=0).grid(row=r, column=1, sticky="w",
                                                                padx=(6, 16))
                vars_[key] = v
                continue
            tk.Label(win, text=label, font=FONT, bg=BG, fg=FG2, anchor="w").grid(
                row=r, column=0, sticky="w", padx=(16, 0), pady=3)
            v = tk.StringVar(value=init)
            e = tk.Entry(win, textvariable=v, font=FONT, bg=BG3, fg=FG, insertbackground=FG,
                         relief="flat", bd=4, width=34)
            e.grid(row=r, column=1, sticky="ew", padx=(6, 16), pady=3)
            vars_[key] = v
            extra.setdefault("first", e)
        err = tk.StringVar(value="")
        n = len(fields) + 1
        tk.Label(win, textvariable=err, font=FONT_SM, bg=BG, fg=ERROR, wraplength=460,
                 justify="left", anchor="w").grid(row=n, column=0, columnspan=2, sticky="w",
                                                  padx=16, pady=(6, 0))
        bf = tk.Frame(win, bg=BG)
        bf.grid(row=n + 1, column=0, columnspan=2, sticky="e", padx=16, pady=(8, 14))

        def go(_=None):
            vals = {k: v.get() for k, v in vars_.items()}
            e = on_ok(vals)
            if e:
                err.set(e)
            else:
                win.destroy()
        tk.Button(bf, text=ok_text, font=FONT, bg=ACCENT, fg="white", activebackground=ACCENT2,
                  activeforeground="white", relief="flat", bd=0, padx=14, pady=5,
                  cursor="hand2", command=go).pack(side="left")
        tk.Button(bf, text="Cancel", font=FONT, bg=BG3, fg=FG, relief="flat", bd=0, padx=14,
                  pady=5, cursor="hand2", command=win.destroy).pack(side="left", padx=(8, 0))
        win.bind("<Return>", go)
        win.update_idletasks()
        win.geometry(f"+{parent.winfo_rootx() + 80}+{parent.winfo_rooty() + 80}")
        if "first" in extra:
            extra["first"].focus_set()
        return win

    def _edit_link_dialog(self, parent, creds, row, insecure, done):
        """Change token / password / expiry / label of an existing public link."""
        import datetime
        base_api = creds["api"]
        fields = [("token", "Token:", row.get("token", "")),
                  ("pw", "New password:", ""),
                  ("expires", "Expires (YYYY-MM-DD):", row.get("expires", "")),
                  ("label", "Label:", row.get("label", ""))]
        if row.get("pw"):
            fields.insert(2, ("rm_pw", "Remove the current password", ""))

        def apply(vals):
            token = vals["token"].strip()
            if token and not re.fullmatch(r"[A-Za-z0-9-]{1,32}", token):
                return "Token: only letters, digits and '-', max 32 characters."
            exp = vals["expires"].strip()
            if exp:
                try:
                    datetime.datetime.strptime(exp, "%Y-%m-%d")
                except ValueError:
                    return "Expiry must look like 2026-12-31 (or leave empty for no expiry)."
            put = {}
            if vals["label"].strip() != (row.get("label") or ""):
                put["label"] = vals["label"].strip()
            if exp != (row.get("expires") or ""):
                put["expireDate"] = exp
            if vals.get("rm_pw"):
                put["password"] = ""
            elif vals["pw"]:
                put["password"] = vals["pw"]
            new_token = token if token and token != row.get("token") else None
            if not put and not new_token:
                return "Nothing changed."

            def work():
                errs, ok = [], []
                try:
                    if put:
                        self._ocs_request("PUT", f"{base_api}/{row['id']}", put, creds["user"],
                                          creds["app_pw"], insecure=insecure)
                        ok.append("settings")
                except Exception as e:
                    errs.append(str(e))
                if new_token:
                    fix = {"name": row["path"], "id": row["id"], "api": base_api,
                           "orig_token": row.get("token", ""), "orig_url": row["url"],
                           "user": creds["user"], "app_pw": creds["app_pw"], "insecure": insecure}
                    try:
                        url, e = self._apply_token(fix, new_token)
                    except Exception as ex:
                        url, e = None, str(ex)
                    if e:
                        errs.append(f"token not changed: {e}")
                    else:
                        ok.append("token")
                if errs:
                    self.after(0, lambda: done("⚠ " + " | ".join(errs) + (
                        f"  (saved: {', '.join(ok)})" if ok else ""), ERROR))
                else:
                    self.after(0, lambda: done(f"✓ Link updated ({', '.join(ok)}).", SUCCESS))
            threading.Thread(target=work, daemon=True).start()
            return None
        self._form_dialog(parent, "Edit link", "✎  EDIT  " + row["path"], fields, "Save", apply)

    def _new_share_dialog(self, parent, creds, path, is_dir, insecure, done):
        """Create a public link for a file/folder that already exists in Nextcloud."""
        fields = [("token", "Token (optional):", ""), ("pw", "Password (optional):", ""),
                  ("days", "Expires in days:", ""), ("label", "Label:", "")]

        def create(vals):
            token = vals["token"].strip()
            if token and not re.fullmatch(r"[A-Za-z0-9-]{1,32}", token):
                return "Token: only letters, digits and '-', max 32 characters."
            days = 0
            if vals["days"].strip():
                try:
                    days = int(vals["days"])
                    if days < 1:
                        raise ValueError
                except ValueError:
                    return "'Expires in days' must be a positive number."
            parent_dir, name = path.rstrip("/").rsplit("/", 1)
            cfg = {"url": creds["api"].split("/ocs/")[0], "user": creds["user"],
                   "app_pw": creds["app_pw"], "remote": parent_dir.strip("/"), "items": [name],
                   "all_items": [name], "password": vals["pw"], "days": days,
                   "label": vals["label"].strip(), "token": token, "insecure": insecure}

            def work():
                try:
                    links, notes, failed, ssl_failed = self._create_share_links(cfg)
                except Exception as e:
                    self.after(0, lambda m=str(e): done(f"⚠ {m}", ERROR))
                    return
                fix = getattr(self, "_token_fix", None)
                self._token_fix = None
                if not links:
                    self.after(0, lambda: done("⚠ " + (notes[0] if notes else "Could not create the link."), ERROR))
                    return
                url = links[0][1]
                self.after(0, lambda: self._copy_quiet(url))
                text = f"✓ Link created and copied: {url}"
                if fix:
                    text += f"   (token not set: {fix.get('error')}; use Edit link to try another)"
                self.after(0, lambda: done(text, WARNING if fix else SUCCESS))
            threading.Thread(target=work, daemon=True).start()
            return None
        self._form_dialog(parent, "Share", "🔗  SHARE  " + path, fields, "Create link", create)

    def _token_dialog(self, fix, links):
        win = tk.Toplevel(self)
        win.title("Custom token not accepted")
        win.configure(bg=BG)
        win.transient(self)
        tk.Label(win, text="⚠  Custom token was not set", font=FONT_LG,
                 bg=BG, fg=WARNING).pack(anchor="w", padx=16, pady=(14, 4))
        err_var = tk.StringVar(value=f"Token '{fix['last_token']}': {fix['error']}.")
        tk.Label(win, textvariable=err_var, font=FONT_SM, bg=BG, fg=FG2,
                 justify="left", wraplength=480).pack(anchor="w", padx=16, pady=(0, 6))
        tk.Label(win, text="Enter another token (letters, digits, '-', max 32):",
                 font=FONT_SM, bg=BG, fg=FG2).pack(anchor="w", padx=16)
        tok_var = tk.StringVar()
        ent = tk.Entry(win, textvariable=tok_var, font=FONT, bg=BG3, fg=FG,
                       insertbackground=FG, relief="flat", bd=4, width=40)
        ent.pack(anchor="w", padx=16, pady=(4, 8))
        ent.focus_set()
        btns = tk.Frame(win, bg=BG)
        btns.pack(fill="x", padx=16, pady=(4, 14))

        def keep():
            win.destroy()
            self._show_links(links)

        def done(url, err, token):
            if err:
                fix["last_token"] = token
                err_var.set(f"Token '{token}': {err}.")
                b_try.configure(state="normal")
                b_keep.configure(state="normal")
                ent.focus_set()
                return
            win.destroy()
            new = [(n, url if n == fix["name"] else u) for n, u in links]
            self._share_acc = new
            self._copy_quiet(url)
            self._set_status("✓ Custom token set and link tested, copied to clipboard.", SUCCESS)
            self._show_links(new)

        def go(_=None):
            tok = tok_var.get().strip()
            if not re.fullmatch(r"[A-Za-z0-9-]{1,32}", tok):
                err_var.set("Only letters, digits and '-' are allowed, max 32 characters.")
                return
            b_try.configure(state="disabled")
            b_keep.configure(state="disabled")
            err_var.set(f"Testing '{tok}'…")

            def work():
                url, err = self._apply_token(fix, tok)
                self.after(0, lambda: done(url, err, tok))
            threading.Thread(target=work, daemon=True).start()

        b_try = tk.Button(btns, text="Try this token", font=FONT, bg=ACCENT, fg="white",
                          activebackground=ACCENT2, activeforeground="white", relief="flat",
                          bd=0, padx=14, pady=5, cursor="hand2", command=go)
        b_try.pack(side="left")
        b_keep = tk.Button(btns, text="Keep random link", font=FONT, bg=BG3, fg=FG,
                           relief="flat", bd=0, padx=14, pady=5, cursor="hand2", command=keep)
        b_keep.pack(side="right")
        ent.bind("<Return>", go)
        win.protocol("WM_DELETE_WINDOW", keep)
        win.update_idletasks()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        win.geometry(f"+{(sw - win.winfo_reqwidth()) // 2}+{(sh - win.winfo_reqheight()) // 2}")

    def _retry_dialog(self, ssl_failed, notes):
        win = tk.Toplevel(self)
        win.title("Share link failed")
        win.configure(bg=BG)
        win.transient(self)
        tk.Label(win, text="⚠  Share link was not created", font=FONT_LG,
                 bg=BG, fg=WARNING).pack(anchor="w", padx=16, pady=(14, 4))
        tk.Label(win, text="\n".join((notes or [])[:3]), font=FONT_SM, bg=BG, fg=FG2,
                 justify="left", wraplength=520).pack(anchor="w", padx=16, pady=(0, 6))
        if ssl_failed:
            tk.Label(win, text="The server certificate could not be verified from this "
                               "computer. 'Ignore SSL check' skips verification for this "
                               "one attempt only.", font=FONT_SM, bg=BG, fg=FG2,
                     justify="left", wraplength=520).pack(anchor="w", padx=16, pady=(0, 6))
        btns = tk.Frame(win, bg=BG)
        btns.pack(fill="x", padx=16, pady=(6, 14))

        def go(insecure):
            win.destroy()
            self._retry_share(insecure=insecure)

        tk.Button(btns, text="Try again", font=FONT, bg=ACCENT, fg="white",
                  activebackground=ACCENT2, activeforeground="white", relief="flat",
                  bd=0, padx=14, pady=5, cursor="hand2",
                  command=lambda: go(False)).pack(side="left")
        if ssl_failed:
            tk.Button(btns, text="Try again (ignore SSL check)", font=FONT, bg=BG3, fg=WARNING,
                      activebackground=WARNING, activeforeground="white", relief="flat",
                      bd=0, padx=14, pady=5, cursor="hand2",
                      command=lambda: go(True)).pack(side="left", padx=(8, 0))
        tk.Button(btns, text="Close", font=FONT, bg=BG3, fg=FG, relief="flat", bd=0,
                  padx=14, pady=5, cursor="hand2",
                  command=win.destroy).pack(side="right")
        win.update_idletasks()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        win.geometry(f"+{(sw - win.winfo_reqwidth()) // 2}+{(sh - win.winfo_reqheight()) // 2}")

    def _read_share_form(self, base):
        c = dict(base)
        url    = self.nc_url_var.get().strip()
        app_pw = self.nc_app_pass_var.get()
        if not url or not app_pw:
            messagebox.showwarning("Share link", "Enter the Nextcloud URL and an app password.")
            return None
        if not url.lower().startswith("http"):
            url = "https://" + url
        token = self.share_token_var.get().strip()
        if token and not re.fullmatch(r"[A-Za-z0-9-]{1,32}", token):
            messagebox.showwarning("Share link",
                                   "Custom token: only letters, digits and '-', max 32 characters.")
            return None
        days, days_s = 0, self.share_days_var.get().strip()
        if days_s:
            try:
                days = int(days_s)
                if days < 1:
                    raise ValueError
            except ValueError:
                messagebox.showwarning("Share link", "'Expires in days' must be a positive number.")
                return None
        c.update(url=url, app_pw=app_pw, token=token, days=days,
                 user=self.nc_user_var.get().strip(),
                 password=self.share_pw_var.get(),
                 label=self.share_label_var.get().strip())
        return c

    def _retry_share(self, insecure=False):
        cfg    = getattr(self, "_share_cfg", None)
        failed = list(getattr(self, "_share_pending", []))
        if not cfg or not failed:
            return
        cfg = self._read_share_form(cfg)          # pick up fields edited after the failure
        if cfg is None:
            return
        self._share_cfg = cfg
        self.btn_retry_share.configure(state="disabled")
        self._set_status("Retrying share link…", FG2)
        c2 = dict(cfg)
        c2["items"]    = failed
        c2["insecure"] = insecure
        threading.Thread(target=self._do_retry_share, args=(c2,), daemon=True).start()

    def _do_retry_share(self, c2):
        try:
            links, notes, failed, ssl_failed = self._create_share_links(c2)
        except Exception as e:
            links, notes, failed, ssl_failed = [], [f"Share link failed: {e}"], list(c2["items"]), False
            log_line(f"SHARE RETRY ERROR {e}")
        self.after(0, lambda: self._after_retry(links, notes, failed, ssl_failed))

    def _after_retry(self, links, notes, failed, ssl_failed):
        self._share_acc = list(getattr(self, "_share_acc", [])) + list(links)
        self._share_pending = list(failed)
        self.btn_retry_share.configure(state="normal" if failed else "disabled")
        if links:
            self._copy_quiet(links[0][1])
        if failed:
            self._set_status("⚠ " + " | ".join(notes), WARNING)
            fix = getattr(self, "_token_fix", None)
            if fix and links:
                self._token_dialog(fix, links)
            elif links:
                self._show_links(links)
            self._retry_dialog(ssl_failed, notes)
        else:
            self._set_status("✓ Share link created, copied to clipboard.", SUCCESS)
            fix = getattr(self, "_token_fix", None)
            if fix and links:
                self._token_dialog(fix, links)
            elif self._share_acc:
                self._show_links(self._share_acc)


class NextcloudSFTPUploader(_Uploader, _TkBase):
    pass


class NextcloudSFTPUploaderPlain(_Uploader, tk.Tk):
    pass


def write_dnd_log(e):
    import traceback
    lines = ["".join(traceback.format_exception(type(e), e, e.__traceback__))]
    try:
        import tkinterdnd2
        base = os.path.join(os.path.dirname(os.path.abspath(tkinterdnd2.__file__)), "tkdnd")
        lines.append(f"tkinterdnd2 file: {tkinterdnd2.__file__}")
        lines.append(f"tkdnd dir: {base}  exists={os.path.isdir(base)}")
        for root, _, files in os.walk(base):
            for f in sorted(files):
                lines.append(os.path.join(root, f))
    except Exception as ex:
        lines.append(f"listing failed: {ex}")
    try:
        with open(os.path.join(os.path.expanduser("~"), "NCSender_dnd.log"),
                  "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
    except Exception:
        pass


def report_crash():
    import traceback
    tb  = traceback.format_exc()
    log = os.path.join(os.path.expanduser("~"), "NCSender_error.log")
    try:
        with open(log, "w", encoding="utf-8") as f:
            f.write(tb)
    except Exception:
        pass
    try:
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror("Startup error", f"{tb[-1500:]}\n\n(saved to {log})")
    except Exception:
        pass


def main():
    global DND_OK, DND_ERR
    install_if_missing("paramiko")
    try:
        install_if_missing("keyring")
    except Exception:
        pass
    try:
        app = NextcloudSFTPUploader()
    except Exception as e:
        if not DND_OK:
            raise
        DND_OK  = False          # tkdnd failed to load -> run without drag & drop
        cause   = e.__context__ or e.__cause__
        DND_ERR = (f"{e} | cause: {cause}" if cause else str(e))[:400]
        write_dnd_log(e)
        # destroy the half-created root window left behind by the failed attempt
        try:
            orphan = getattr(tk, "_default_root", None)
            if orphan is not None:
                orphan.destroy()
        except Exception:
            pass
        tk._default_root = None
        app = NextcloudSFTPUploaderPlain()
    app.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        report_crash()
