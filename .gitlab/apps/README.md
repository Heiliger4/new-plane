# GitLab container builds

The shared build template uses the GitLab runner tagged `eaglelion` and pushes
images to Harbor using `DOCKER_REGISTRY`, `DOCKER_USER_NAME`, and
`DOCKER_PASSWORD`. Set those as GitLab CI/CD variables; do not put credentials
in this repository.

The API, live, web, admin, and space jobs build on the `main`, `qa`, and `prod`
branches. They publish `elstproject-tracker/<service>:<branch>` images, matching
the tags used by the Kubernetes overlays. Frontend Dockerfiles use the repository
root as their build context because they build shared workspace packages.

Frontend URLs are compiled into Vite bundles during the Docker build. Set
`VITE_MAIN_PUBLIC_URL` as a GitLab CI/CD variable to the development frontend
URL. QA and production default to `https://qa.trackerapi.eaglelionsystems.com`
and `https://trackerapi.eaglelionsystems.com`; override `VITE_QA_PUBLIC_URL`
or `VITE_PROD_PUBLIC_URL` in GitLab if those hosts change. The same host is
passed for API, admin, space, live, and web URLs, with their corresponding
paths (`/api`, `/super-admin`, `/spaces`, `/live`).
