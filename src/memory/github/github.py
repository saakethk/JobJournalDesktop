
from pathlib import Path
from typing import Optional
from collections.abc import Generator
import requests
import os
from datetime import datetime, timedelta
import time
from contextlib import contextmanager
import base64
import hashlib

from .models import (
    AuthStatus, AuthFile, DeviceCodeRes,
    SuccessAuthStatus, RetryGithubError,
    NewRepoResult, ReadRepoResult,
    UpdateRepoResult, InternalGithubError,
    RepoContentItem,
)

class Github:
    """Client for GitHub OAuth device-flow authentication and repository operations."""

    _API_BASE = "https://api.github.com"
    _OAUTH_TOKEN_URL = "https://github.com/login/oauth/access_token"
    _DEVICE_CODE_URL = "https://github.com/login/device/code"
    _OAUTH_HEADERS = {"Accept": "application/json"}
    _TIMEOUT = 15
    _REFRESH_OFFSET_SECS = 3600

    _RETRY_AUTH_ERRORS = {
        AuthStatus.EXPIRED: "Authorization token expired. Restart authentication process.",
        AuthStatus.ACCESS_DENIED: "Access was denied to user's Github account. Restart authentication process.",
    }
    _INTERNAL_AUTH_ERRORS = {
        AuthStatus.UNSUPPORTED_GRANT_TYPE: "Unsupported grant type encountered.",
        AuthStatus.INCORRECT_CLIENT_CREDS: "Incorrect client credentials encountered.",
        AuthStatus.INCORRECT_DEVICE_CODE: "Incorrect device code encountered.",
        AuthStatus.DEVICE_FLOW_DISABLED: "Github app configured wrong. Device flow is disabled.",
    }

    def __init__(self, path: str = "auth.json"):
        self.client_id = self._load_client_id()
        self.path = Path(path)
        self.file: Optional[AuthFile] = None

    # Public API

    def update_status(self) -> bool:
        """Check cached credentials, refreshing if needed. Returns True if re-auth is required."""
        if not self.path.exists():
            return True
        return self._is_auth_expired(self._load_auth_file(), self._REFRESH_OFFSET_SECS)

    def start_auth_flow(self) -> Generator[DeviceCodeRes | str, None, SuccessAuthStatus]:
        """Run GitHub's OAuth device flow, yielding the verification prompt and progress."""
        try:
            with requests.Session() as session:
                session.headers.update(self._OAUTH_HEADERS)
                code_res = self._request_device_code(session)
                yield code_res

                auth_status = yield from self._poll_for_token(session, code_res)
                self.file = self._save_auth_file(auth_status)
                return auth_status
        except requests.RequestException as exc:
            raise RetryGithubError("Failed to complete request. Check your internet connection.") from exc

    def create_github_repo(
        self,
        name: str,
        description: str = "",
        private: bool = True,
        auto_init: bool = False,
    ) -> NewRepoResult:
        """Create a new repository under the authenticated user's account."""
        with self._api_session() as session:
            parsed = self._request_json(
                session,
                "POST",
                f"{self._API_BASE}/user/repos",
                "Error encountered with creating Github repository",
                json={"name": name, "description": description, "private": private, "auto_init": auto_init},
            )
            return NewRepoResult.model_validate(parsed)

    def read_github_repo(
        self,
        repo: str,
        owner: Optional[str] = None,
        path: str = "",
        ref: Optional[str] = None,
        recursive: bool = False,
        include_content: bool = True,
    ) -> ReadRepoResult:
        """Read file(s) or directory contents from a Github repository."""
        with self._api_session() as session:
            resolved_owner = owner or self._get_authenticated_owner(session)
            items = self._fetch_repo_path(session, resolved_owner, repo, path, ref, recursive, include_content)
            return ReadRepoResult(owner=resolved_owner, repo=repo, path=path, ref=ref, items=items)

    def update_github_repo(
        self,
        repo: str,
        folder_path: str | Path,
        owner: Optional[str] = None,
        branch: Optional[str] = None,
        target_path: str = "",
        commit_message: Optional[str] = None,
        delete_missing: bool = False,
        ignore_hidden: bool = True,
    ) -> UpdateRepoResult:
        """Sync a local folder to a Github repository in a single atomic commit."""
        local_files = self._collect_local_files(folder_path, target_path, ignore_hidden)
        if not local_files and not delete_missing:
            raise InternalGithubError(f"No files found to upload in: {folder_path}")

        folder_name = Path(folder_path).name
        prefix = target_path.strip("/")

        with self._api_session() as session:
            resolved_owner = owner or self._get_authenticated_owner(session)
            base_url = f"{self._API_BASE}/repos/{resolved_owner}/{repo}"
            repo_meta = self._request_json(session, "GET", base_url, "Failed to fetch repository metadata")
            resolved_branch = branch or repo_meta["default_branch"]

            ref_res = session.get(f"{base_url}/git/ref/heads/{resolved_branch}", timeout=self._TIMEOUT)
            if ref_res.status_code in (404, 409):
                if not local_files:
                    return UpdateRepoResult(owner=resolved_owner, repo=repo, branch=resolved_branch, updated_files=[], deleted_files=[], up_to_date=True)
                first_path, first_data = next(iter(local_files.items()))
                init_sha = self._bootstrap_empty_repo(
                    session, base_url, resolved_branch, first_path, first_data,
                    commit_message or f"Initialize repository from {folder_name}",
                )
                if len(local_files) == 1:
                    return UpdateRepoResult(owner=resolved_owner, repo=repo, branch=resolved_branch, commit_sha=init_sha, updated_files=[first_path], deleted_files=[], up_to_date=False)
                ref_res = session.get(f"{base_url}/git/ref/heads/{resolved_branch}", timeout=self._TIMEOUT)

            ref_res.raise_for_status()
            head_sha = ref_res.json()["object"]["sha"]
            commit_data = self._request_json(session, "GET", f"{base_url}/git/commits/{head_sha}", "Failed to fetch HEAD commit")
            base_tree_sha = commit_data["tree"]["sha"]
            tree_data = self._request_json(session, "GET", f"{base_url}/git/trees/{base_tree_sha}?recursive=1", "Failed to fetch repository tree")

            remote_blobs = {item["path"]: item["sha"] for item in tree_data.get("tree", []) if item["type"] == "blob"}
            to_upsert = [(path, data) for path, data in local_files.items() if remote_blobs.get(path) != self._git_blob_sha(data)]

            scope_prefix = f"{prefix}/" if prefix else ""
            to_delete = [path for path in remote_blobs if path.startswith(scope_prefix) and path not in local_files] if delete_missing else []

            if not to_upsert and not to_delete:
                return UpdateRepoResult(owner=resolved_owner, repo=repo, branch=resolved_branch, commit_sha=head_sha, updated_files=[], deleted_files=[], up_to_date=True)

            msg = commit_message or f"Update {folder_name} ({len(to_upsert)} updated, {len(to_delete)} deleted)"
            new_commit_sha = self._commit_tree_changes(session, base_url, resolved_branch, head_sha, base_tree_sha, to_upsert, to_delete, msg)
            return UpdateRepoResult(
                owner=resolved_owner,
                repo=repo,
                branch=resolved_branch,
                commit_sha=new_commit_sha,
                updated_files=[path for path, _ in to_upsert],
                deleted_files=to_delete,
                up_to_date=False,
            )

    # Private helpers: credentials & OAuth

    @staticmethod
    def _load_client_id() -> str:
        if (client_id := os.getenv("GITHUB_CLIENT_ID")):
            return client_id
        raise InternalGithubError("Github client id not found in environment.")

    def _load_auth_file(self) -> AuthFile:
        try:
            self.file = AuthFile.model_validate_json(self.path.read_text(encoding="utf-8"))
            return self.file
        except OSError as exc:
            raise RetryGithubError("Problem with loading authentication file.") from exc

    def _save_auth_file(self, status: SuccessAuthStatus) -> AuthFile:
        now = datetime.now()
        auth_file = AuthFile(
            auth_token=status.access_token,
            refresh_token=status.refresh_token,
            auth_exp_timestamp=(now + timedelta(seconds=status.expires_in)).timestamp(),
            refresh_exp_timestamp=(now + timedelta(seconds=status.refresh_token_expires_in)).timestamp(),
        )
        try:
            self.path.write_text(auth_file.model_dump_json(), encoding="utf-8")
            return auth_file
        except OSError as exc:
            raise RetryGithubError("Failed to save auth file.") from exc

    def _refresh_token(self, status: AuthFile) -> SuccessAuthStatus:
        res = requests.post(
            self._OAUTH_TOKEN_URL,
            headers=self._OAUTH_HEADERS,
            json={
                "client_id": self.client_id,
                "grant_type": "refresh_token",
                "refresh_token": status.refresh_token,
            },
            timeout=self._TIMEOUT,
        )
        res.raise_for_status()
        parsed = res.json()
        if "error" in parsed:
            raise InternalGithubError("Failed to refresh token.")
        return SuccessAuthStatus.model_validate(parsed)

    def _is_auth_expired(self, status: AuthFile, offset_secs: int) -> bool:
        check_ts = (datetime.now() + timedelta(seconds=offset_secs)).timestamp()
        if check_ts <= status.auth_exp_timestamp:
            return False
        if check_ts < status.refresh_exp_timestamp:
            self.file = self._save_auth_file(self._refresh_token(status))
            return False
        return True

    def _request_device_code(self, session: requests.Session) -> DeviceCodeRes:
        res = session.post(self._DEVICE_CODE_URL, json={"client_id": self.client_id}, timeout=self._TIMEOUT)
        res.raise_for_status()
        parsed = res.json()
        if "error" in parsed:
            err_msg = parsed.get("error_description") or parsed["error"]
            raise InternalGithubError(f"Error encountered with authenticating github: {err_msg}")
        return DeviceCodeRes.model_validate(parsed)

    def _check_auth_status(self, session: requests.Session, code_res: DeviceCodeRes) -> SuccessAuthStatus | AuthStatus:
        res = session.post(
            self._OAUTH_TOKEN_URL,
            json={
                "client_id": self.client_id,
                "device_code": code_res.device_code,
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            },
            timeout=self._TIMEOUT,
        )
        res.raise_for_status()
        parsed = res.json()

        if "access_token" in parsed:
            return SuccessAuthStatus.model_validate(parsed)
        if "error" not in parsed:
            raise InternalGithubError("Did not encounter expected response when checking AuthStatus")

        state = parsed["error"]
        try:
            return AuthStatus(state)
        except ValueError as exc:
            raise InternalGithubError(f"Unexpected auth state encountered: {state}") from exc

    def _poll_for_token(self, session: requests.Session, code_res: DeviceCodeRes) -> Generator[str, None, SuccessAuthStatus]:
        expiration_time = time.monotonic() + code_res.expires_in
        while (time_remaining := expiration_time - time.monotonic()) > 0:
            yield f"Waiting for authentication (Time Remaining: {time_remaining:.0f}s)"
            time.sleep(code_res.interval)

            status = self._check_auth_status(session, code_res)
            if isinstance(status, SuccessAuthStatus):
                yield "Authentication completed"
                return status

            if status == AuthStatus.SLOW_DOWN:
                time.sleep(code_res.interval)
            elif status in self._RETRY_AUTH_ERRORS:
                raise RetryGithubError(self._RETRY_AUTH_ERRORS[status])
            elif status in self._INTERNAL_AUTH_ERRORS:
                raise InternalGithubError(self._INTERNAL_AUTH_ERRORS[status])

        raise RetryGithubError("Authorization token expired. Restart authentication process.")

    # Private helpers: API & repository operations

    @contextmanager
    def _api_session(self) -> Generator[requests.Session, None, None]:
        if self.update_status():
            raise RetryGithubError("Authentication expired. User needs to reauthenticate.")
        assert self.file is not None

        with requests.Session() as session:
            session.headers.update({
                "Authorization": f"Bearer {self.file.auth_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            })
            yield session

    def _request_json(self, session: requests.Session, method: str, url: str, error_msg: str, **kwargs):
        res = session.request(method, url, timeout=self._TIMEOUT, **kwargs)
        res.raise_for_status()
        parsed = res.json()
        if isinstance(parsed, dict) and "error" in parsed:
            raise InternalGithubError(error_msg)
        return parsed

    def _get_authenticated_owner(self, session: requests.Session) -> str:
        user = self._request_json(session, "GET", f"{self._API_BASE}/user", "Failed to resolve authenticated Github user.")
        if "login" not in user:
            raise InternalGithubError("Failed to resolve authenticated Github user.")
        return user["login"]

    @staticmethod
    def _decode_content(raw_content: Optional[str], encoding: Optional[str]) -> Optional[str]:
        if raw_content is None or encoding != "base64":
            return raw_content
        try:
            return base64.b64decode(raw_content).decode("utf-8")
        except UnicodeDecodeError:
            return None

    def _fetch_repo_path(
        self,
        session: requests.Session,
        owner: str,
        repo: str,
        target_path: str,
        ref: Optional[str],
        recursive: bool,
        include_content: bool,
    ) -> list[RepoContentItem]:
        clean_path = target_path.strip("/")
        url = f"{self._API_BASE}/repos/{owner}/{repo}/contents"
        if clean_path:
            url = f"{url}/{clean_path}"

        params = {"ref": ref} if ref else None
        parsed = self._request_json(session, "GET", url, "Error encountered with reading Github repository", params=params)

        if isinstance(parsed, dict):
            content = self._decode_content(parsed.get("content"), parsed.get("encoding")) if include_content else None
            return [RepoContentItem.model_validate({**parsed, "content": content})]

        items: list[RepoContentItem] = []
        for entry in parsed:
            entry_type = entry.get("type")
            should_recurse = (entry_type == "dir" and recursive) or (entry_type == "file" and include_content)
            if should_recurse:
                items.extend(self._fetch_repo_path(session, owner, repo, entry["path"], ref, recursive, include_content))
            else:
                items.append(RepoContentItem.model_validate(entry))
        return items

    @staticmethod
    def _git_blob_sha(data: bytes) -> str:
        return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()

    @staticmethod
    def _collect_local_files(folder_path: str | Path, target_path: str, ignore_hidden: bool) -> dict[str, bytes]:
        root = Path(folder_path)
        if not root.is_dir():
            raise InternalGithubError(f"Folder path does not exist or is not a directory: {root}")

        prefix = target_path.strip("/")
        files: dict[str, bytes] = {}
        for file_path in sorted(root.rglob("*")):
            if not file_path.is_file():
                continue
            rel_parts = file_path.relative_to(root).parts
            if "__pycache__" in rel_parts or (ignore_hidden and any(p.startswith(".") for p in rel_parts)):
                continue
            rel = file_path.relative_to(root).as_posix()
            remote_path = f"{prefix}/{rel}" if prefix else rel
            files[remote_path] = file_path.read_bytes()
        return files

    def _bootstrap_empty_repo(
        self,
        session: requests.Session,
        base_url: str,
        branch: str,
        first_path: str,
        first_data: bytes,
        message: str,
    ) -> str:
        init_res = self._request_json(
            session,
            "PUT",
            f"{base_url}/contents/{first_path}",
            "Failed to initialize empty Github repository",
            json={
                "message": message,
                "content": base64.b64encode(first_data).decode("ascii"),
                "branch": branch,
            },
        )
        return init_res["commit"]["sha"]

    def _commit_tree_changes(
        self,
        session: requests.Session,
        base_url: str,
        branch: str,
        head_sha: str,
        base_tree_sha: str,
        to_upsert: list[tuple[str, bytes]],
        to_delete: list[str],
        message: str,
    ) -> str:
        tree_entries = []
        for path, data in to_upsert:
            blob = self._request_json(
                session,
                "POST",
                f"{base_url}/git/blobs",
                f"Failed to upload blob for {path}",
                json={"content": base64.b64encode(data).decode("ascii"), "encoding": "base64"},
            )
            tree_entries.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})

        tree_entries.extend({"path": path, "mode": "100644", "type": "blob", "sha": None} for path in to_delete)

        new_tree = self._request_json(
            session,
            "POST",
            f"{base_url}/git/trees",
            "Failed to create git tree",
            json={"base_tree": base_tree_sha, "tree": tree_entries},
        )
        new_commit = self._request_json(
            session,
            "POST",
            f"{base_url}/git/commits",
            "Failed to create git commit",
            json={"message": message, "tree": new_tree["sha"], "parents": [head_sha]},
        )
        self._request_json(
            session,
            "PATCH",
            f"{base_url}/git/refs/heads/{branch}",
            "Failed to update branch reference",
            json={"sha": new_commit["sha"]},
        )
        return new_commit["sha"]