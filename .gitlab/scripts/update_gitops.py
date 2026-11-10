import os
import pathlib
import re
import subprocess


def run(*command: str) -> str:
    return subprocess.check_output(command, text=True).strip()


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


def main() -> None:
    branch = os.environ["CI_COMMIT_BRANCH"]
    source_commit = os.environ["CI_COMMIT_SHA"]
    environment = os.environ["TARGET_ENV"]
    service = os.environ["SERVICE"]
    registry = os.environ["DOCKER_REGISTRY"].rstrip("/")
    repository = os.environ["IMAGE_REPOSITORY"].strip("/")
    image_tag = f"{service}-{environment}-{os.environ['CI_COMMIT_SHORT_SHA']}"

    later_changes = run(
        "git", "diff", "--name-only", f"{source_commit}..origin/{branch}"
    ).splitlines()
    if any(relevant_to_service(path, service) for path in later_changes):
        print(f"Skipping stale {service} image; newer {service} source changes are on {branch}.")
        return

    workloads = ("api", "worker", "beat-worker") if service == "api" else (service,)
    changed_paths = []
    for workload in workloads:
        path = pathlib.Path(
            "infrastructure/kubernetes/services"
        ) / workload / "overlays" / environment / "kustomization.yaml"
        content = path.read_text()
        pattern = re.compile(
            rf"(- name: eagleup-{re.escape(service)}\s*\n"
            rf"\s*newName: )[^\n]*(\n\s*newTag: )[^\n]+"
        )
        updated, replacements = pattern.subn(
            rf"\g<1>{registry}/{repository}\g<2>{image_tag}", content
        )
        if replacements != 1:
            raise SystemExit(
                f"Expected one eagleup-{service} image in {path}, found {replacements}"
            )
        if updated != content:
            path.write_text(updated)
            changed_paths.append(str(path))

    if not changed_paths:
        print("Image tags already match; nothing to commit.")
        return

    subprocess.run(["git", "add", *changed_paths], check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode == 0:
        print("Image tags already match; nothing to commit.")
        return

    subprocess.run(
        [
            "git",
            "commit",
            "-m",
            f"ci({environment}): deploy {service} at {os.environ['CI_COMMIT_SHORT_SHA']} [skip ci]",
        ],
        check=True,
    )
    subprocess.run(["git", "push", "origin", f"HEAD:{branch}"], check=True)


if __name__ == "__main__":
    main()
