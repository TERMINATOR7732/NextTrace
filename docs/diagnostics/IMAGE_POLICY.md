# Diagnostic Container Image Policy & Build Procedure (M07)

## 1. Policy

- Every diagnostic container image **must** be pinned by an immutable `sha256:` digest in `apps/agent/src/nexttrace_agent/execution/registry.py` (`APPROVED_IMAGE_DIGESTS`).
- Mutable tags (such as `:latest`) are rejected by `is_approved_image_ref()`.
- The agent **never** pulls images automatically at job execution time and **never** accepts image names, tags, entrypoints, or commands from job payloads.
- The base image in `apps/agent/diagnostics/Dockerfile` is pinned by digest and runs as non-root UID/GID `65532:65532` with `ENTRYPOINT ["python", "-m", "nexttrace_agent.diagnostics.entrypoint"]`.

## 2. Local Build & Verification Procedure

When Docker Engine is available on a build workstation:

```powershell
# 1. Build the minimal diagnostic runner image
docker build -f apps/agent/diagnostics/Dockerfile -t nexttrace-diagnostic-runner:m07 apps/agent

# 2. Inspect the immutable repo/image digest
docker inspect --format='{{index .RepoDigests 0}}' nexttrace-diagnostic-runner:m07

# 3. Verify non-root user and read-only rootfs compatibility
docker run --rm --read-only --cap-drop=ALL --security-opt=no-new-privileges:true --network=none `
  nexttrace-diagnostic-runner:m07 `
  diagnostic.log_pattern_analysis '{"log_excerpt":"502 Bad Gateway","rule_set":"all"}'
```

> **Note:** On workstations without Docker Engine installed, `DockerSandboxProvider` fails closed with `SANDBOX_UNAVAILABLE` / `SANDBOX_IMAGE_MISSING`.
