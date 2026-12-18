"""Sync the local `experiences/` folder to a private GitHub repository via OAuth Device Flow.

Setup:
  1. Create a GitHub OAuth App at https://github.com/settings/developers
     and check "Enable Device Flow" (no client secret needed for desktop apps).
  2. Add to `.env`:
     GITHUB_CLIENT_ID=your_client_id

Usage:
  python scripts/sync_github.py
  python scripts/sync_github.py --repo my-experiences --dry-run
"""

import argparse
import base64
import hashlib
import os
import time
import webbrowser
from pathlib import Path

import requests
from dotenv import load_dotenv

GITHUB_API = "https://api.github.com"
TOKEN_CACHE = Path.home() / ".resume_model_github_token"
SKIP_NAMES = {".DS_Store", "__pycache__"}


def github_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def oauth_device_flow(client_id: str, scope: str = "repo") -> str:
    resp = requests.post(
        "https://github.com/login/device/code",
        headers={"Accept": "application/json"},
        data={"client_id": client_id, "scope": scope},
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()

    print(f"Open {data['verification_uri']} and enter code: {data['user_code']}")
    webbrowser.open(data["verification_uri"])

    interval = int(data.get("interval", 5))
    deadline = time.time() + int(data["expires_in"])

    while time.time() < deadline:
        time.sleep(interval)
        token_resp = requests.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": client_id,
                "device_code": data["device_code"],
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            },
            timeout=15,
        )
        token_resp.raise_for_status()
        payload = token_resp.json()

        if "access_token" in payload:
            return payload["access_token"]
        err = payload.get("error")
        if err == "authorization_pending":
            continue
        if err == "slow_down":
            interval += 5
            continue
        raise RuntimeError(f"GitHub OAuth failed: {payload}")

    raise TimeoutError("GitHub OAuth device flow timed out.")


def get_token(client_id: str, logout: bool = False) -> str:
    if logout and TOKEN_CACHE.exists():
        TOKEN_CACHE.unlink()

    if TOKEN_CACHE.exists():
        cached = TOKEN_CACHE.read_text().strip()
        if cached:
            check = requests.get(f"{GITHUB_API}/user", headers=github_headers(cached), timeout=15)
            if check.status_code == 200:
                return cached

    token = oauth_device_flow(client_id)
    TOKEN_CACHE.write_text(token)
    TOKEN_CACHE.chmod(0o600)
    return token


def ensure_repo(token: str, repo_name: str, private: bool = True) -> tuple[str, str]:
    headers = github_headers(token)
    user_resp = requests.get(f"{GITHUB_API}/user", headers=headers, timeout=15)
    user_resp.raise_for_status()
    owner = user_resp.json()["login"]

    repo_resp = requests.get(f"{GITHUB_API}/repos/{owner}/{repo_name}", headers=headers, timeout=15)
    if repo_resp.status_code == 200:
        return owner, repo_resp.json()["default_branch"]
    if repo_resp.status_code != 404:
        repo_resp.raise_for_status()

    create_resp = requests.post(
        f"{GITHUB_API}/user/repos",
        headers=headers,
        json={"name": repo_name, "private": private, "auto_init": True},
        timeout=15,
    )
    create_resp.raise_for_status()
    return owner, create_resp.json()["default_branch"]


def git_blob_sha(data: bytes) -> str:
    header = f"blob {len(data)}\0".encode()
    return hashlib.sha1(header + data).hexdigest()


def collect_local_files(root: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_NAMES or part.startswith(".") for part in path.relative_to(root).parts):
            continue
        rel = path.relative_to(root).as_posix()
        files[rel] = path.read_bytes()
    return files


def sync_folder(
    token: str,
    owner: str,
    repo: str,
    branch: str,
    local_dir: Path,
    dry_run: bool = False,
) -> None:
    headers = github_headers(token)

    ref_resp = requests.get(
        f"{GITHUB_API}/repos/{owner}/{repo}/git/ref/heads/{branch}",
        headers=headers,
        timeout=15,
    )
    ref_resp.raise_for_status()
    head_sha = ref_resp.json()["object"]["sha"]

    commit_resp = requests.get(
        f"{GITHUB_API}/repos/{owner}/{repo}/git/commits/{head_sha}",
        headers=headers,
        timeout=15,
    )
    commit_resp.raise_for_status()
    base_tree_sha = commit_resp.json()["tree"]["sha"]

    tree_resp = requests.get(
        f"{GITHUB_API}/repos/{owner}/{repo}/git/trees/{base_tree_sha}?recursive=1",
        headers=headers,
        timeout=15,
    )
    tree_resp.raise_for_status()
    remote_blobs = {
        item["path"]: item["sha"]
        for item in tree_resp.json().get("tree", [])
        if item["type"] == "blob"
    }

    local_files = collect_local_files(local_dir)
    to_upsert = [
        (path, data)
        for path, data in local_files.items()
        if remote_blobs.get(path) != git_blob_sha(data)
    ]
    to_delete = [path for path in remote_blobs if path not in local_files]

    if not to_upsert and not to_delete:
        print(f"Already up to date with {owner}/{repo} ({branch}).")
        return

    print(f"Syncing {owner}/{repo} ({branch}): {len(to_upsert)} updated/added, {len(to_delete)} deleted")
    if dry_run:
        for path, _ in to_upsert:
            print(f"  + {path}")
        for path in to_delete:
            print(f"  - {path}")
        return

    tree_entries = []
    for path, data in to_upsert:
        blob_resp = requests.post(
            f"{GITHUB_API}/repos/{owner}/{repo}/git/blobs",
            headers=headers,
            json={"content": base64.b64encode(data).decode("ascii"), "encoding": "base64"},
            timeout=15,
        )
        blob_resp.raise_for_status()
        tree_entries.append(
            {"path": path, "mode": "100644", "type": "blob", "sha": blob_resp.json()["sha"]}
        )

    for path in to_delete:
        tree_entries.append({"path": path, "mode": "100644", "type": "blob", "sha": None})

    new_tree_resp = requests.post(
        f"{GITHUB_API}/repos/{owner}/{repo}/git/trees",
        headers=headers,
        json={"base_tree": base_tree_sha, "tree": tree_entries},
        timeout=15,
    )
    new_tree_resp.raise_for_status()

    new_commit_resp = requests.post(
        f"{GITHUB_API}/repos/{owner}/{repo}/git/commits",
        headers=headers,
        json={
            "message": f"Sync {local_dir.name} ({len(to_upsert)} updated, {len(to_delete)} deleted)",
            "tree": new_tree_resp.json()["sha"],
            "parents": [head_sha],
        },
        timeout=15,
    )
    new_commit_resp.raise_for_status()

    update_ref_resp = requests.patch(
        f"{GITHUB_API}/repos/{owner}/{repo}/git/refs/heads/{branch}",
        headers=headers,
        json={"sha": new_commit_resp.json()["sha"]},
        timeout=15,
    )
    update_ref_resp.raise_for_status()
    print(f"Synced to https://github.com/{owner}/{repo}")


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Sync experiences/ to GitHub via OAuth Device Flow.")
    parser.add_argument("--dir", default="experiences", help="Local folder to sync")
    parser.add_argument("--repo", default="resume-experiences", help="Target GitHub repo name")
    parser.add_argument("--public", action="store_true", help="Create repo as public if missing")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without pushing")
    parser.add_argument("--logout", action="store_true", help="Clear cached token and re-authenticate")
    args = parser.parse_args()

    client_id = os.environ.get("GITHUB_CLIENT_ID")
    if not client_id:
        raise SystemExit("Missing GITHUB_CLIENT_ID in environment or .env")

    local_dir = Path(args.dir)
    if not local_dir.is_dir():
        raise SystemExit(f"Directory not found: {local_dir}")

    token = get_token(client_id, logout=args.logout)
    owner, branch = ensure_repo(token, args.repo, private=not args.public)
    sync_folder(token, owner, args.repo, branch, local_dir, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
