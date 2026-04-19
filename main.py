import os
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import git
from fastapi import FastAPI, HTTPException
from google.cloud import secretmanager
from pydantic import BaseModel

app = FastAPI(title="Vertex Code Writer API", version="1.0.0")


@dataclass(frozen=True)
class GitHubSettings:
    project_id: str
    repo_branch: str
    github_owner: str
    github_repo: str
    github_secret_id: str


def get_github_settings() -> GitHubSettings:
    project_id = os.environ.get("GCP_PROJECT_ID")
    github_owner = os.environ.get("GITHUB_OWNER")
    github_repo = os.environ.get("GITHUB_REPO")
    repo_branch = os.environ.get("REPO_BRANCH", "main")
    github_secret_id = os.environ.get("GITHUB_SECRET_ID", "github-pat")

    missing = []
    if not project_id:
        missing.append("GCP_PROJECT_ID")
    if not github_owner:
        missing.append("GITHUB_OWNER")
    if not github_repo:
        missing.append("GITHUB_REPO")

    if missing:
        raise HTTPException(
            status_code=500,
            detail=f"Missing required environment variables: {', '.join(missing)}",
        )

    return GitHubSettings(
        project_id=project_id,
        repo_branch=repo_branch,
        github_owner=github_owner,
        github_repo=github_repo,
        github_secret_id=github_secret_id,
    )


def get_github_token(settings: GitHubSettings) -> str:
    client = secretmanager.SecretManagerServiceClient()
    name = (
        f"projects/{settings.project_id}/secrets/"
        f"{settings.github_secret_id}/versions/latest"
    )
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("utf-8").strip()


def build_authenticated_url(settings: GitHubSettings) -> str:
    token = get_github_token(settings)
    return (
        f"https://oauth2:{token}@github.com/"
        f"{settings.github_owner}/{settings.github_repo}.git"
    )


def get_public_repo_url(settings: GitHubSettings) -> str:
    return f"https://github.com/{settings.github_owner}/{settings.github_repo}"


class WriteFileSandboxRequest(BaseModel):
    path: str
    content: str


class WriteFileSandboxResponse(BaseModel):
    status: str
    final_path: str
    bytes_written: int


class WriteFileRequest(BaseModel):
    file_path: str
    content: str
    commit_message: str
    author_name: str = "Vertex AI Agent"
    author_email: str = "vertex-agent@smartseller-490511.iam.gserviceaccount.com"


class WriteFileResponse(BaseModel):
    status: str
    commit_sha: str
    file_path: str
    repo_url: str
    backend: str
    timestamp: str


@app.post("/write-file", response_model=WriteFileResponse)
async def write_file(request: WriteFileRequest):
    settings = get_github_settings()

    normalized = Path(request.file_path).as_posix()
    if normalized.startswith("/") or ".." in Path(normalized).parts:
        raise HTTPException(status_code=400, detail="file_path inválido")

    authenticated_url = build_authenticated_url(settings)

    with tempfile.TemporaryDirectory() as tmpdir:
        try:
            repo = git.Repo.clone_from(
                authenticated_url,
                tmpdir,
                branch=settings.repo_branch,
                depth=1,
            )

            repo.config_writer().set_value("user", "name", request.author_name).release()
            repo.config_writer().set_value("user", "email", request.author_email).release()

            target_path = Path(tmpdir) / normalized
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(request.content, encoding="utf-8")

            repo.index.add([normalized])
            commit = repo.index.commit(
                request.commit_message,
                author=git.Actor(request.author_name, request.author_email),
                committer=git.Actor(request.author_name, request.author_email),
            )

            repo.remote("origin").set_url(build_authenticated_url(settings))
            repo.remote("origin").push(settings.repo_branch)

            return WriteFileResponse(
                status="success",
                commit_sha=commit.hexsha,
                file_path=normalized,
                repo_url=get_public_repo_url(settings),
                backend="github",
                timestamp=datetime.utcnow().isoformat() + "Z",
            )

        except git.GitCommandError as e:
            raise HTTPException(status_code=500, detail=f"Git operation failed: {str(e)}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))


@app.post("/write-file-sandbox", response_model=WriteFileSandboxResponse)
async def write_file_sandbox(request: WriteFileSandboxRequest):
    sandbox_dir = Path("/tmp/smartpyme_sandbox").resolve()
    requested_path = Path(request.path)

    if requested_path.is_absolute() or ".." in requested_path.parts:
        raise HTTPException(
            status_code=400,
            detail="Invalid path: must be relative and not contain '..'",
        )

    final_path = (sandbox_dir / requested_path).resolve()

    try:
        final_path.relative_to(sandbox_dir)
    except ValueError:
        raise HTTPException(status_code=400, detail="Path traversal attempt")

    final_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        encoded_content = request.content.encode("utf-8")
        bytes_written = final_path.write_bytes(encoded_content)

        return WriteFileSandboxResponse(
            status="success",
            final_path=str(final_path),
            bytes_written=bytes_written,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
async def health():
    return {"status": "ok", "backend": "github"}