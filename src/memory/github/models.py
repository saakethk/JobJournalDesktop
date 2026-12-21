""" Schemas for interfacing with Github """

from pydantic import BaseModel, HttpUrl, Field
from enum import StrEnum
from typing import Literal, Optional
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

# ERROR DEFINITION

class GithubError(Exception):
    pass

class RetryGithubError(GithubError):
    pass

class InternalGithubError(GithubError):
    pass

# RESPONSE VALIDATION

class DeviceCodeRes(BaseModel):
    device_code: str
    user_code: str
    verification_uri: HttpUrl
    expires_in: int = Field(gt=0)
    interval: int = Field(gt=0)

class AuthStatus(StrEnum):
    PENDING = "authorization_pending"
    SLOW_DOWN = "slow_down"
    EXPIRED = "expired_token"
    UNSUPPORTED_GRANT_TYPE = "unsupported_grant_type"
    INCORRECT_CLIENT_CREDS = "incorrect_client_credentials"
    INCORRECT_DEVICE_CODE = "incorrect_device_code"
    ACCESS_DENIED = "access_denied"
    DEVICE_FLOW_DISABLED = "device_flow_disabled"
    
class SuccessAuthStatus(BaseModel):
    access_token: str
    refresh_token: str
    scope: str
    token_type: str
    refresh_token_expires_in: int = Field(gt=0)
    expires_in: int = Field(gt=0)

class NewRepoInit(BaseModel):
    name: str
    description: str
    private: bool
    auto_init: bool # initializes repository with README

class NewRepoResult(BaseModel):
    id: int
    node_id: str
    name: str
    full_name: str
    private: bool
    owner: dict
    html_url: str
    description: str
    fork: bool
    url: str
    forks_url: str
    keys_url: str
    collaborators_url: str
    teams_url: str
    hooks_url: str

class ReadRepoInit(BaseModel):
    repo: str
    owner: Optional[str] = None
    path: str = ""
    ref: Optional[str] = None
    recursive: bool = False
    include_content: bool = True

class RepoContentItem(BaseModel):
    name: str
    path: str
    sha: str
    size: int
    type: Literal["file", "dir", "symlink", "submodule"] | str
    html_url: Optional[str] = None
    download_url: Optional[str] = None
    content: Optional[str] = None

class ReadRepoResult(BaseModel):
    owner: str
    repo: str
    path: str
    ref: Optional[str] = None
    items: list[RepoContentItem]

class UpdateRepoInit(BaseModel):
    repo: str
    folder_path: str | Path
    owner: Optional[str] = None
    branch: Optional[str] = None
    target_path: str = ""
    commit_message: Optional[str] = None
    delete_missing: bool = False
    ignore_hidden: bool = True

class UpdateRepoResult(BaseModel):
    owner: str
    repo: str
    branch: str
    commit_sha: Optional[str] = None
    updated_files: list[str]
    deleted_files: list[str]
    up_to_date: bool

# LOCAL AUTH FILE

class AuthFile(BaseModel):
    auth_token: str
    refresh_token: str
    auth_exp_timestamp: float
    refresh_exp_timestamp: float