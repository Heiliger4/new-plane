import os
import pathlib
import re
import subprocess
import tempfile


GITOPS_REPOSITORY_URL = "https://gitlab.com/Gech21/elst-postman-argocd.git"
GITOPS_BRANCH = "main"


def run(*command: str, cwd: pathlib.Path | None = None) -> str:
    return subprocess.check_output(command, cwd=cwd, text=True).strip()


def relevant_to_service(path: str, service: str) -> bool:
    if service == "api":
        return path.startswith(("apps/api/", "seed/"))
    return path.startswith(
        ("apps/live/", "infrastructure/docker/live/", "packages/", "patches/")
    ) or path in {
        "package.json",
        "pnpm-lock.yaml",
        "pnpm-workspace.yaml",
        "turbo.json",
        ".npmrc",
    }


def clone_gitops_repository(directory: pathlib.Path) -> pathlib.Path:
    askpass = directory / "git-askpass"
    askpass.write_text(
        "#!/bin/sh\n"
        'case "$1" in\n'
        '  *Username*) printf "%s\\n" "oauth2" ;;\n'
        '  *Password*) printf "%s\\n" "$GITOPS_PUSH_TOKEN" ;;\n'
        '  *) exit 1 ;;\n'
        "esac\n"
    )
    askpass.chmod(0o700)

    git_env = os.environ.copy()
    git_env.update({"GIT_ASKPASS": str(askpass), "GIT_TERMINAL_PROMPT": "0"})
    target = directory / "argocd"
    subprocess.run(
        [
            "git",
            "clone",
            "--branch",
            GITOPS_BRANCH,
            "--single-branch",
            GITOPS_REPOSITORY_URL,
            str(target),
        ],
        check=True,
        env=git_env,
    )
    return target


def main() -> None:
    branch = os.environ["CI_COMMIT_BRANCH"]
    source_commit = os.environ["CI_COMMIT_SHA"]
    environment = os.environ["TARGET_ENV"]
    service = os.environ["SERVICE"]
    registry = os.environ["DOCKER_REGISTRY"].removeprefix("https://").removeprefix("http://").rstrip("/")
    release_image = os.environ["CONTAINER_RELEASE_IMAGE_DEV"].strip("/")
    repository, _ = release_image.rsplit(":", 1)
    image_tag = f"dev-{os.environ['CI_COMMIT_SHORT_SHA']}"

    subprocess.run(["git", "fetch", "origin", branch], check=True)
    if subprocess.run(
        ["git", "merge-base", "--is-ancestor", source_commit, f"origin/{branch}"]
    ).returncode != 0:
        print(f"Skipping stale {service} image; its commit is no longer on {branch}.")
        return

    later_changes = run(
        "git",
        "diff",
        "--name-only",
        f"{source_commit}..origin/{branch}",
    ).splitlines()
    if any(relevant_to_service(path, service) for path in later_changes):
        print(f"Skipping stale {service} image; newer {service} source changes are on {branch}.")
        return

    with tempfile.TemporaryDirectory(prefix="eaglelion-gitops-") as temp_dir:
        gitops_dir = clone_gitops_repository(pathlib.Path(temp_dir))
        subprocess.run(["git", "config", "user.name", "GitLab CI"], cwd=gitops_dir, check=True)
        subprocess.run(
            ["git", "config", "user.email", "gitlab-ci@users.noreply.gitlab.com"],
            cwd=gitops_dir,
            check=True,
        )

        gitops_path = pathlib.Path(
            "services", f"eaglelion-{service}", "overlays", environment, "kustomization.yaml"
        )
        manifest = gitops_dir / gitops_path
        content = manifest.read_text()
        pattern = re.compile(
            rf"(- name: eaglelion-{re.escape(service)}\s*\n"
            rf"\s*newName: )[^\n]*(\n\s*newTag: )[^\n]+"
        )
        updated, replacements = pattern.subn(
            rf"\g<1>{registry}/{repository}\g<2>{image_tag}", content
        )
        if replacements != 1:
            raise SystemExit(
                f"Expected one eaglelion-{service} image in {gitops_path}, found {replacements}"
            )
        if updated == content:
            print(f"{service} image tag already matches; nothing to commit.")
            return

        manifest.write_text(updated)
        subprocess.run(["git", "add", str(gitops_path)], cwd=gitops_dir, check=True)
        subprocess.run(
            [
                "git",
                "commit",
                "-m",
                f"ci(dev): deploy eaglelion-{service} at {image_tag} [skip ci]",
            ],
            cwd=gitops_dir,
            check=True,
        )
        subprocess.run(
            ["git", "push", "origin", f"HEAD:{GITOPS_BRANCH}"],
            cwd=gitops_dir,
            check=True,
        )


if __name__ == "__main__":
    main()
