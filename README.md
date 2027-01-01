# Nextcloud SFTP Uploader (ncsender)

A desktop GUI tool for uploading large files and folders to a Nextcloud server. At home it sends them directly over SSH/SFTP; from anywhere else it can use the normal Nextcloud address (HTTPS) and copes with the timeouts that break big uploads behind Cloudflare.

Built for home lab setups where the official Nextcloud desktop client struggles with very large files (10 GB+).

---

![Main window](docs/main.png)

![Share link created after the upload](docs/share-link.png)

![Browse, edit and delete existing share links](docs/browse.png)

## Why this exists

The official Nextcloud desktop client uses WebDAV chunked uploads. When a file is fully uploaded, the server must **assemble all chunks into one file** (the MOVE phase). For very large files this can take several minutes – and if the connection times out during assembly (e.g. due to Cloudflare Tunnel), the entire upload is restarted from scratch.

This tool avoids that problem entirely by sending files **directly over SSH/SFTP** into a temp directory on the server. When that directory is on the same filesystem as the Nextcloud data, the final move is an **atomic kernel rename** (`mv`) – instantaneous regardless of file size – followed by a `files:scan` to register the files in Nextcloud's database.

Away from home, where SSH is not reachable, choose **HTTPS**. It uses chunks too, but when the connection drops during assembly it does not start over: it leaves the chunks alone, waits until the server is done, and then reads pieces of the finished file back to check that it is complete.

---

## Features

- **Two ways of sending**: *SFTP* (home network, fastest) and *HTTPS* (from anywhere, through the Nextcloud URL; no SSH, no sudo, no extra ports)
- HTTPS: survives dropped connections, continues an interrupted upload (within 24 h), verifies the file on the server, and warns if the file lies in a folder synced by the official client
- Upload files and folders of any size (tested with 120 GB+); drag & drop onto the window
- **Public share link right after the upload** – custom token (`/s/mylink`), link password, expiry, label; the token is verified (read back and tested) and the link is copied to the clipboard
- **Browse all existing public share links** of your Nextcloud user (also ones made in the browser): filter, sort, copy again, **edit** (token, password, expiry, label) or **delete** (stop sharing) one or many at once
- **Share something that is already on the server**: pick any file or folder from your Nextcloud and create a link for it
- **Target folder picker**: the *Browse…* button next to *Target folder* lists your Nextcloud folders (needs the URL, NC User and app password)
- **SSH host key verification** – on the first connection you confirm the server's fingerprint; if it ever changes, the connection is stopped before any password is sent
- Login with **password** or **SSH key file** (OpenSSH / PEM, optional passphrase)
- Progress bar with real-time speed and ETA
- Automatic `files:scan` after upload – files appear in Nextcloud immediately
- Fresh SFTP session per file – fixes `Bad message` / `Socket closed` errors on multi-file folders
- Configurable **Server temp dir** and a **free-space check** before the upload starts
- On failure it shows how far it got and how much space is left on the server, and writes a log
- Clean tmp button – removes leftover temp files if an upload was interrupted
- Remember credentials option – passwords are stored in the **system keyring** (Windows Credential Manager), never in the settings file; "Forget saved passwords" button
- Cancel button works at any stage
- Remembers the window size between sessions

---

## Download

Go to the [Releases](../../releases) page and download the latest `NCSender.exe`. Check its SHA-256 against the value in the release notes.

No installation required – just run the exe.

> **Note:** Windows Defender / SmartScreen or other antivirus software may flag the exe as suspicious because it is not code-signed. This is a false positive ("More info" → "Run anyway"). If you prefer, run it from source (see below).

---

## Requirements

### Client (Windows)
- Windows 10 or newer
- No Python or additional software needed (for the exe)

### Server
For **HTTPS** you only need the Nextcloud URL, your user name and an **app password** (Settings → Security). Everything below is for **SFTP**:
- Linux with SSH access
- Nextcloud installed (tested with Nextcloud 29–33)
- User with `sudo` access
- The web server user is `www-data` (Debian / Ubuntu default). The tool uses it for file ownership and for `occ`; other setups are not supported yet.
- For the instant move, the temp dir should be on the same filesystem as the Nextcloud data directory. If it is not, the move becomes a copy – slower and it needs the space twice.
- **The temp dir must not be RAM (tmpfs).** On many systems `/tmp` is tmpfs, so very large uploads fail there. Choose a folder on disk, e.g. `~/.nc_tmp`, in **Server temp dir**.
- Share links need a Nextcloud **app password** (Settings → Security). Custom tokens need the admin option `shareapi_allow_custom_tokens`.

---

## Configuration

Fill in the fields in the GUI (for HTTPS only Nextcloud URL, NC User, NC app password and Target folder):

- **Send via** – *SFTP* or *HTTPS*; the choice is remembered
- **Nextcloud URL** – e.g. `https://cloud.example.com`; **NC app password** – from Nextcloud Settings → Security (needed for HTTPS, share links and the folder picker)
- **Host** – SSH server IP or hostname, e.g. `192.168.1.100` (on the first connection you will be asked to confirm the server's fingerprint)
- **Port** – SSH port, default `22`
- **SSH User** – your Linux username
- **Login with** – *Password*, or *Key file* (browse to your private key; fill in the passphrase if it is encrypted)
- **sudo Password** – needed for the move and the scan
- **NC User** – your Nextcloud username
- **data/ path** – path to the Nextcloud data directory, e.g. `/var/www/html/nextcloud/data`
- **occ path** – path to the Nextcloud occ script, e.g. `/var/www/html/nextcloud/occ`
- **Target folder** – destination folder inside Nextcloud, e.g. `/Downloads`
- **Server temp dir** – where files are uploaded first; use a folder on disk, not tmpfs (see Requirements)
- **Share link panel** – optional link password, expiry (days), label and custom token (not remembered). **Browse share links** lists, edits and deletes existing links.

Use **Test connection** to check SSH and the sudo password (or, with HTTPS, the address and the app password).

Tick **Remember login credentials** and/or **Remember sudo password** to keep them in the system keyring between sessions. If the PC has no keyring, passwords are not saved.

---

## How it works

SFTP:

```
Windows                          Linux Server
───────                          ────────────
Select file/folder
        │
        ▼
SSH connect ─────────────────► Create <temp dir>/.nc_upload_<random>/
        │                      check free space
        ▼
SFTP upload ─────────────────► <temp dir>/.nc_upload_<random>/<file>
(fresh session per file)
        │
        ▼
sudo script ─────────────────► mv → /nextcloud/data/user/files/SHARE/<file>
                                chown www-data:www-data
                                chmod 640
                                occ files:scan
        │
        ▼
✓ Done – file visible in Nextcloud
```

HTTPS: files up to 50 MB are sent in one request. Bigger ones go in 50 MB chunks (Cloudflare's free plan refuses requests over 100 MB), then the server joins them. If the answer does not arrive (Cloudflare gives up after 100 s), the program keeps checking every few seconds until the server has finished, and then compares eight pieces of the file, including the very end, with the original.

---

## Comparison with official Nextcloud client

**Protocol**
- Official client: WebDAV (chunked upload)
- This tool: SSH/SFTP or HTTPS (WebDAV chunked upload)

**Works through Cloudflare Tunnel**
- Official client: ✗ – times out during chunk assembly (MOVE phase)
- This tool: ✓ – HTTPS mode waits for the server instead of sending again (SSH itself does not pass through Cloudflare)

**File size limit**
- Official client: ~10–20 GB in practice
- This tool: SFTP no limit set by the tool (tested with 120 GB+); HTTPS up to about 900 GB in theory

**Requires SSH access to server**
- Official client: ✗
- This tool: only for SFTP (SSH login and sudo); HTTPS needs just an app password

**Auto-sync**
- Official client: ✓ – monitors folders and syncs automatically
- This tool: ✗ – manual upload only

**Speed on LAN**
- Both: ~90 MB/s (limited by network, not the tool)

---

## Troubleshooting

Logs are written to your home folder (`C:\Users\<you>\`):
- `NCSender_upload.log` – every upload (start, free space, errors)
- `NCSender_error.log` – a crash while starting the program
- `NCSender_dnd.log` – why drag & drop is unavailable, if it is

**`Bad message` or `Socket closed` on folder upload**
Already handled – the tool opens a fresh SFTP session for each file. If it still happens, open an Issue with the log.

**HTTPS: "The server is joining the file…" takes minutes**
Normal for files of several GB. Do not send the file again. If you close the program, send the same file later – it will notice that the server has finished, or continue.

**HTTPS: `the file on the server is damaged or cut off`**
Something interfered while the server was joining the file, for example the official client sending the same file. Keep the original and send it again from a folder that is not synced.

**`Not enough free space`**
Choose another **Server temp dir** on a bigger disk.

**`files:scan` fails**
Check that the `occ path` field points to the correct location. Default is `/var/www/html/nextcloud/occ`.

**Upload succeeds but file not visible in Nextcloud**
Run `files:scan` manually on the server:
```bash
sudo -u www-data php /var/www/html/nextcloud/occ files:scan <username> --quiet
```

**`Server host key was not trusted`**
You answered No to the fingerprint question, or the server's key changed. Compare the fingerprint with the one on the server (`ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`). To reset, delete the server's line from `~/.nextcloud_sftp_uploader_known_hosts`.

**`Key is encrypted`**
Enter the key passphrase. PuTTY `.ppk` keys must be converted to OpenSSH format first.

---

## Security notes

- Passwords (SSH, key passphrase, sudo, NC app password) are saved only if you tick the "Remember" boxes, and then **only in the system keyring**. The settings file `~/.nextcloud_sftp_uploader.json` (in your user folder) contains host, user and paths, but no passwords.
- The sudo password is sent to `sudo` through a pseudo-terminal on the SSH connection.
- Temp files are created in the temp dir with `chmod 700` (owner-only access); the directory name includes 16 random hex characters.
- **SSH host key verification.** The first time you connect to a server, the program shows its fingerprint (SHA256, same format as `ssh-keygen -lf`) and asks you to confirm it. The key is remembered in `~/.nextcloud_sftp_uploader_known_hosts`. If the key of a known server ever changes, the connection is stopped with a warning **before any password is sent**; you can then trust the new key (e.g. after reinstalling the server) or abort. To forget a server, delete its line from that file.
- `sudo` means root on your server. Use a dedicated account if you can.

---

## Run from source

```
pip install -r requirements.txt
python ncsender2.py
```
Needs Python 3 with Tk. Optional files next to the script: `icon.ico` / `icon.png` (window icon) and `created.png` (the logo in the header; clicking it opens the author's page).

Share links also use `certifi` for HTTPS checks. The release exe is built with [Nuitka](https://nuitka.net/) (one-file, no console window).

---

## License

MIT License – do whatever you want with it. See [LICENSE](LICENSE). The libraries it uses have their own licenses – see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---

## Author

Made by [nyorbee](https://www.facebook.com/ajtiguy)
