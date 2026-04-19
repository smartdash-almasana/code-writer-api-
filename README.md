# code-writer-api

Servicio Cloud Run para que Vertex escriba archivos en el repo GitHub de SmartPyme.

## Variables de entorno
- GCP_PROJECT_ID
- GITHUB_OWNER
- GITHUB_REPO
- REPO_BRANCH=main
- GITHUB_SECRET_ID=github-pat

## Endpoint
POST /write-file

Body JSON:
{
  "file_path": "src/modulo.py",
  "content": "contenido completo",
  "commit_message": "feat: add modulo"
}
