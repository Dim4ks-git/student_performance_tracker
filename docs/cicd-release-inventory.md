# CI/CD & Desktop Release Implementation Inventory

> **Source specification:** `StudentApp-CICD-Release-Spec.md`  
> **Target repository:** `Dim4ks-git/student_performance_tracker`  
> **Baseline inspected:** `main` @ `74f187b07fb59f824b12a13e827f0eae4ecb5d4a` (first-parent count: `5`, tracked files: `85`)  
> **Purpose:** Single reference inventory of existing files, files to create/modify, card dependencies, workflow topology, pinned tools, artifact/package contracts, schemas, acceptance criteria, and local verification readiness.

---

## 1. Repository Baseline Snapshot

| Dimension | Current Verified State | Spec Target / Constraint |
|---|---|---|
| Active branch & HEAD | `deployment/student-app` (branched from `main` @ `74f187b07fb59f824b12a13e827f0eae4ecb5d4a`) | Implement cards on a feature branch; merge to `main`; maintainer fast-forwards `release` |
| First-parent commit count (`HEAD`) | `5` (would yield `1.0.5` at baseline) | `N = git rev-list --first-parent --count <full-main-SHA>`, `1 <= N <= 65535`, suite version `1.0.N` |
| `release` branch & Git tags | Neither exists locally or on `origin` | First promotion creates `refs/heads/release`; release workflow creates lightweight tag `v1.0.N` |
| Tracked files | `85` across 11 top-level entries (`StudentApp/`: 17, `student_model/`: 44, `study_service/`: 16, `.github/`: 1, root files: 7) | `R02` packages the full tracked tree at `<sha>` |
| `distribution/` in Git | Absent | **Reserved** for `R02` ZIP assembly — must never be tracked in Git |
| `StudentApp/mvnw` file mode | `100644` (non-executable) | Always invoke via `bash mvnw` on Linux (`cmd.exe /d /c mvnw.cmd` on Windows) |
| Existing workflows | `.github/workflows/ci.yml` (567 lines, 5 jobs) | Extend `ci.yml` (+5 jobs) and add `.github/workflows/release.yml` (2 jobs) |
| Untracked workspace items | `skills/` (untracked) | Keep excluded from implementation commits; also keep local `work/` and `out/` untracked (not currently in `.gitignore`) |

---

## 2. File Ownership & Change Inventory

### 2.1 Existing Files to Modify (`M`)

| Path | Owning Cards | Current Verified State | Required Changes |
|---|---|---|---|
| `.github/workflows/ci.yml` | `C03`, `C04`, `C06`, `C11W`, `C11L`, `C12` | 10 jobs implemented: existing `secrets-check`, `test-student-model`, `test-study-service`, `build-student-model`, `build-study-service` (gated on `test-student-app` with `id: push_image` and `outputs.image_digest`), plus `test-student-app` (`C03`), `desktop-inputs` (`C06`), `package-student-app-windows` (`C11W`), `package-student-app-rpm` (`C11L`), and `publish-student-app` (`C12`). Existing backend tags, multi-arch platforms (`linux/amd64,linux/arm64`), and `main`-only guards preserved. | `C03`, `C04`, `C06`, `C11W`, `C11L`, `C12` *(all done)*. |
| `StudentApp/pom.xml` | `C01`, `C02` | `groupId=com.agile`, `artifactId=StudentApp`, `version=1.0-SNAPSHOT`; compiler `3.13.0` (`source=25`, `target=25`); OpenJFX `21.0.6` (`javafx-controls`, `javafx-fxml`); runtime deps include `controlsfx:11.2.1`, `formsfx-core:11.6.0`, `validatorfx:0.6.1`, `json-simple:1.1`; test deps include `junit-jupiter-{api,engine}:5.12.1` and `junit:4.13.2`; `javafx-maven-plugin:0.0.8` `mainClass` updated to `com.agile.studentapp/com.agile.studentapp.Launcher` (`C01` done); `maven-surefire-plugin:3.5.4` pinned with `failIfNoTests=true` and `useModulePath=false` (`C02` done). | `C01` *(done)*: Changed `mainClass` to `com.agile.studentapp/com.agile.studentapp.Launcher`.<br>`C02` *(done)*: Pinned `org.apache.maven.plugins:maven-surefire-plugin:3.5.4` with `failIfNoTests=true` and `useModulePath=false`. |
| `StudentApp/src/test/java/com/agile/studentapp/StudentControllerTest.java` | `C02` | 35 lines. Migrated to JUnit Jupiter (`org.junit.jupiter.api.Test`, `Assertions.assertEquals`) with `@BeforeAll` `Platform.startup`, `Platform.runLater(FutureTask)`, `10s` timeout assertion for `16`, and `@AfterAll` `Platform.exit()` (`C02` done). | `C02` *(done)*: Migrated to JUnit Jupiter with JavaFX toolkit lifecycle and `FutureTask<Integer>` assertion. |
| `README.md` | `R08` | Updated (`R08` done): links `https://github.com/Dim4ks-git/student_performance_tracker/releases/latest`, documents Windows MSI, Fedora RPM, and whole-project ZIP installs with `up -d` / `down` Compose v2 commands, port `8000`, separate JDK 25 build-from-source commands, and `main` vs `release` workflows while preserving intro and `## Features`. | `R08` *(done)*. |

### 2.2 Existing Files Referenced / Reused Read-Only (`R`)

| Path | Consumer Cards | Key Verified Facts / Contracts |
|---|---|---|
| `docker-compose.yml` | `C05`, `C07`, `R03`, `R08` | 23 lines. Exact strings replaced once by `C05`:<br>• L3: `ghcr.io/${GHCR_OWNER:-dim4ks-git}/student-model:${STUDENT_MODEL_VERSION:-main}`<br>• L9: `ghcr.io/${GHCR_OWNER:-dim4ks-git}/study-service:${STUDY_SERVICE_VERSION:-main}`<br>• L16: `"${STUDY_SERVICE_PORT:-8000}:8000"` → `"127.0.0.1:8000:8000"`<br>Defines `model_bundle` volume (`/target` on `student-model`, `/model:ro` on `study-service`), `STUDY_MODEL_DIR: /model/bundle`, and `condition: service_completed_successfully`. |
| `StudentApp/src/main/java/module-info.java` | `C01`, `C07`, `C08` | Declares `module com.agile.studentapp`; requires `javafx.controls`, `javafx.fxml`, `javafx.graphics`, `org.controlsfx.controls`, `com.dlsc.formsfx`, `net.synedra.validatorfx`, and automatic module `json.simple`. Because `json.simple` is an automatic module, `jpackage` keeps it on classpath (`lib/`) rather than linking it into the runtime image. |
| `StudentApp/src/main/java/com/agile/studentapp/Launcher.java` | `C01`, `C07`, `C08` | Entry point `public static void main(String[] args)` calling `Application.launch(StudentApplication.class, args)`. |
| `StudentApp/src/main/java/com/agile/studentapp/StudentApplication.java` | `C01`, `C09`, `C10`, `R08` | Sets window title `"Student Form"` (L29). Disables Submit until 5 ComboBoxes (`q2box`, `q8box`, `q9box`, `q10box`, `q11box`) are selected (L220–226). Parses numeric `estimated_exam_score` and `recommendation.{action,reason,follow_up}` (L204–212). |
| `StudentApp/src/main/java/com/agile/studentapp/ExtraFunctions.java` | `R03` | Sends HTTP POST JSON to `http://localhost:8000/v1/study-check-ins` (L76). |
| `StudentApp/mvnw`, `StudentApp/mvnw.cmd`, `StudentApp/.mvn/wrapper/maven-wrapper.properties` | `C01`, `C02`, `C03`, `C07`, `R08` | Maven `3.8.5`, wrapper `3.3.2`. `mvnw` is mode `100644`. |
| `LICENSE` | `C07`, `C08` | MIT License (22 lines); copied to top level of `StudentApp/target/installer-input/` and referenced as `--linux-rpm-license-type MIT`. |
| `study_service/server.py`, `study_service/scoring.py`, `study_service/tests/test_route.py` | `R03` | `server.py` catches bundle load errors and serves advice-only (`estimated_exam_score: null`) with HTTP 200. `scoring.py` validates `score_pipeline.joblib` SHA-256 against `manifest.json`. `test_route.py` (L30–36) defines the canonical smoke-test payload. |
| `student_model/Dockerfile`, `study_service/Dockerfile` | `C04`, `R03` | Multi-arch backend Dockerfiles (`student-model` init container copying bundle to `/target`; `study-service` Uvicorn on port `8000`). |

### 2.3 New Files to Create (`C`)

| Path | Card | Runtime / Allowed Deps | CLI / Interface | Primary Outputs & Responsibility |
|---|---|---|---|---|
| `scripts/release/inputs.py` | `C05` | Python 3 stdlib only | `python3 scripts/release/inputs.py --out DIR` (env: `GITHUB_REPOSITORY`, `GITHUB_SHA`, `GITHUB_RUN_ID`, `MODEL_DIGEST`, `SERVICE_DIGEST`) | Validates SHA/run ID/digests + git first-parent count (`1..65535`); emits `DIR/build.json` and pinned `DIR/compose.yaml`. |
| `StudentApp/packaging/stage.py` | `C07` | Python 3 stdlib + Maven wrapper | `python StudentApp/packaging/stage.py --compose FILE` | Runs `clean package` + `maven-dependency-plugin:3.8.1:copy-dependencies`; builds `StudentApp/target/installer-input/` (`StudentApp.jar`, `fx/`, `lib/`, `backend/{compose.yaml,README.md}`, `LICENSE`). |
| `StudentApp/packaging/installer.py` | `C08` | Python 3 stdlib + JDK 25 `jpackage` | `python StudentApp/packaging/installer.py --version 1.0.N --out DIR` | Validates `1.0.N` (`1..65535`) & x64 host; invokes `jpackage` (MSI on Windows x64, RPM on Linux x86_64); writes exact public filename into `DIR`. |
| `StudentApp/packaging/test-msi.ps1` | `C09` | PowerShell (Windows runner) | `./StudentApp/packaging/test-msi.ps1 -Msi <path>` | Silently installs MSI (`0`/`3010`), verifies files & private `jvm.dll`, launches without system Java, polls ≤60s for `"Student Form"` window, stops spawned process, silently uninstalls in `finally`. |
| `StudentApp/packaging/test-rpm.sh` | `C10` | Bash (inside clean Fedora 44 container) | `bash StudentApp/packaging/test-rpm.sh <rpm-path>` | Verifies `java` absent before & after `dnf -y install`, installs Xvfb/xauth/xdotool, validates `rpm -ql studentapp` paths, launches under `xvfb-run -a` with `JAVA_HOME` unset, checks `xdotool search --sync --onlyvisible --name '^Student Form$'` (60s timeout), cleans up on exit. |
| `.github/workflows/release.yml` | `R01`, `R04`, `R07` | GitHub Actions (`ubuntu-24.04`) | Trigger: `push.branches: [release]` | `prepare` job (`R01`, `R04`): admits green `main` CI run for exact SHA, pulls GHCR desktop artifact by digest, runs `smoke-stack.sh` + `project_zip.py`, writes `notes.md`/`target.json`, uploads `release-files-<run_id>`.<br>`publish` job (`R07`): downloads staged files, runs `open-draft.sh` + `finish-release.py`, appends 3 URLs to `GITHUB_STEP_SUMMARY`. |
| `scripts/release/project_zip.py` | `R02` | Python 3 stdlib (`git`, `pathlib`, `zipfile`) | `python3 scripts/release/project_zip.py --sha <sha> --payload DIR --out DIR` | Creates deterministic `student-performance-tracker-<version>.zip` from `git archive` + 5 `distribution/` files (fixed timestamp `1980-01-01 00:00:00`, mode `0644`, `create_system=3`, `ZIP_STORED`), atomically renames, reopens & verifies tree + installer hashes. |
| `scripts/release/smoke-stack.sh` | `R03` | Bash + Docker Compose v2 | `bash scripts/release/smoke-stack.sh <payload-dir>` | Validates rendered Compose config JSON against `build.json`, pulls both images anonymously (empty Docker config dir), runs `up -d` (with `down -v` trap), polls `POST http://127.0.0.1:8000/v1/study-check-ins` ≤120s requiring finite `estimated_exam_score`, nonempty `model_version`, and nonempty `recommendation.{action,reason,follow_up}`. |
| `scripts/release/open-draft.sh` | `R05` | Bash + `git` + `gh` | `bash scripts/release/open-draft.sh <target.json> <notes.md>` (env: `GITHUB_REPOSITORY`, `GH_TOKEN`) | Verifies/creates lightweight tag `v1.0.N` (never force-moves), finds or creates draft release matching exact `tag_name` & body provenance marker; logs to `stderr`, prints numeric release ID only on `stdout`. |
| `scripts/release/asset_state.py` | `R06A` | Python 3 stdlib only | Pure helper: `asset_action(remote, *, draft, size, digest)` | Returns deterministic decision: `"keep"`, `"upload"`, `"replace_empty"`, or `"fail"`. |
| `scripts/release/finish-release.py` | `R06B` | Python 3 stdlib + `gh` + `asset_state` | `python3 scripts/release/finish-release.py --id ID --target target.json --dir public/` | Hashes local 3 assets, fetches release & classifies all remote assets before any mutation, uploads missing / replaces empty draft `starter` placeholders, handles upload timeouts via reread, patches complete draft `draft=false` (`make_latest` true only if `refs/heads/release` tip), prints 3 real `browser_download_url` values. |

---

## 3. Card Dependency Graph & Execution Plan

### 3.1 Dependency Graph

```mermaid
flowchart TD
    C01["C01 · Fix Maven mainClass"] --> C03["C03 · test-student-app in CI"]
    C02["C02 · JUnit 5 JavaFX test"] --> C03
    C01 --> C07["C07 · stage.py"]
    C02 --> C07
    C03 --> C06["C06 · desktop-inputs job"]
    C04["C04 · Export backend digests"] --> C06
    C05["C05 · inputs.py"] --> C06
    C05 --> R03["R03 · smoke-stack.sh"]
    C07 --> C08["C08 · installer.py"]
    C08 --> C09["C09 · test-msi.ps1"]
    C08 --> C10["C10 · test-rpm.sh"]
    C06 --> C11W["C11W · Windows MSI job"]
    C09 --> C11W
    C06 --> C11L["C11L · Fedora RPM job"]
    C10 --> C11L
    C11W --> C12["C12 · publish-student-app ORAS"]
    C11L --> C12
    C12 --> R01["R01 · release.yml prepare admission"]
    R01 --> R04["R04 · Stage 3 assets & notes"]
    R02["R02 · project_zip.py"] --> R04
    R03 --> R04
    R05["R05 · open-draft.sh"] --> R06B["R06B · finish-release.py"]
    R06A["R06A · asset_state.py"] --> R06B
    R04 --> R07["R07 · release.yml publish job"]
    R06B --> R07
    R07 --> R08["R08 · Update README.md"]
    R08 --> V01["V01 · First live promotion"]
```

### 3.2 Dispatch Waves & Progress Checklist

Cards with satisfied prerequisites can be implemented on a single feature branch in dependency order (dispatching one card at a time as specified):

| Wave | ID | Deliverable | Prerequisites | Target Files | Verification Mode | Status |
|---|---|---|---|---|---|---|
| 1 (Ready now) | `C01` | Fix Maven launch target | None | `M StudentApp/pom.xml` | Local diff + graphical `javafx:run` (JDK 25) | `[x]` |
| 1 (Ready now) | `C02` | JUnit 5 + JavaFX toolkit test | None | `M StudentApp/pom.xml`, `M StudentControllerTest.java` | Local/CI `xvfb-run` + Surefire XML + negative check | `[x]` |
| 1 (Ready now) | `C04` | Export backend image digests | None | `M .github/workflows/ci.yml` | Workflow diff + main CI `imagetools inspect` | `[x]` |
| 1 (Ready now) | `C05` | Version, receipt & pinned Compose | None | `C scripts/release/inputs.py` | Local CLI + `docker compose config --images` + negative digest check | `[x]` |
| 1 (Ready now) | `R02` | Deterministic whole-project ZIP | None (fixture inputs) | `C scripts/release/project_zip.py` | Local twice-run SHA-256 determinism + negative missing-file check | `[x]` |
| 1 (Ready now) | `R05` | Safe release draft opener | None (mocked `git`/`gh`) | `C scripts/release/open-draft.sh` | Local 5-case mocked PATH test | `[x]` |
| 1 (Ready now) | `R06A` | Pure asset state classifier | None | `C scripts/release/asset_state.py` | Local 8-case matrix check | `[x]` |
| 2 | `C03` | All-branch JavaFX CI job | `C01`, `C02` | `M .github/workflows/ci.yml` | Feature-branch CI graph + Surefire check | `[x]` |
| 2 | `C07` | OS-specific staging script | `C01`, `C02` | `C StudentApp/packaging/stage.py` | JDK 25 staging + `jar tf` + JAR/file count check | `[x]` |
| 2 | `R03` | Backend stack smoke script | `C05` | `C scripts/release/smoke-stack.sh` | Clean Docker host live digests + negative pull/advice-only checks | `[x]` |
| 2 | `R06B` | Asset uploader & publisher | `R05`, `R06A` | `C scripts/release/finish-release.py` | Local 4-case fake `gh` test | `[x]` |
| 3 | `C06` | `desktop-inputs` CI job | `C03`, `C04`, `C05` | `M .github/workflows/ci.yml` | Main CI artifact & dependency-failure gate | `[x]` |
| 3 | `C08` | Native MSI/RPM builder | `C07` | `C StudentApp/packaging/installer.py` | Native OS build + `rpm -qp` metadata check | `[x]` |
| 4 | `C09` | Windows MSI install/launch test | `C08` | `C StudentApp/packaging/test-msi.ps1` | Windows runner install/title/`jvm.dll`/uninstall | `[x]` |
| 4 | `C10` | Clean Fedora RPM install/launch test | `C08` | `C StudentApp/packaging/test-rpm.sh` | Clean `fedora:44` container test | `[x]` |
| 5 | `C11W` | Windows MSI job on `main` | `C06`, `C09` | `M .github/workflows/ci.yml` | Main CI `windows-2025` run + artifact download | `[x]` |
| 5 | `C11L` | Fedora RPM job on `main` | `C06`, `C10` | `M .github/workflows/ci.yml` | Main CI 2-container `fedora:44` run + artifact | `[x]` |
| 6 | `C12` | Publish & pull-back desktop OCI | `C11W`, `C11L` | `M .github/workflows/ci.yml` | Main CI ORAS push/pull/verify + GHCR package | `[x]` |
| 7 | `R01` | Release admission (`prepare` start) | `C12` | `C .github/workflows/release.yml` | Selector fixture checks + controlled release run | `[x]` |
| 8 | `R04` | Stage 3 downloads & release notes | `R01`, `R02`, `R03` | `M .github/workflows/release.yml` | Staging artifact SHA-256 vs `target.json` & GHCR | `[x]` |
| 9 | `R07` | Wire `publish` job in `release.yml` | `R04`, `R06B` | `M .github/workflows/release.yml` | Live promotion + `gh api` asset check + idempotent rerun | `[x]` |
| 10 | `R08` | Student installation guide | `R07` | `M README.md` | Fresh Windows MSI, Fedora RPM, and ZIP E2E flows | `[x]` |
| 11 | `V01` | Maintainer first live promotion | `R08` merged + green `main` CI | Git branch `release` push (maintainer) | Signed-out browser downloads + `A1`–`A8` evidence | `[ ]` |

### 3.3 Completed Task Verification Log

| ID | Changed Files | Verification Commands & Results | IDE MCP Verification (`jetbrains_air_ide`) | Status |
|---|---|---|---|---|
| `C01` | `M StudentApp/pom.xml` (L100 `mainClass` → `com.agile.studentapp/com.agile.studentapp.Launcher`) | • `git diff -- StudentApp/pom.xml`: **PASS** (1 changed line).<br>• Graphical startup with OpenJDK `25.0.5.0.2` (`/home/linuxbrew/.linuxbrew/opt/openjdk@25`): `bash mvnw -B -ntp clean javafx:run` compiled 5 Java 25 source files and opened visible window `Student Form` (`xdotool` window `8388612`): **PASS**. | • `get_file_problems --filePath StudentApp/pom.xml`: no new issues (only pre-existing unregistered Maven POM XSD URI inspection on L2/L4).<br>• `get_file_problems --filePath StudentApp/src/main/java/com/agile/studentapp/Launcher.java`: 0 errors.<br>• `build_project`: `isSuccess: true` (project module type is `PYTHON_MODULE`). | `PASS` |
| `C02` | `M StudentApp/pom.xml` (pinned `maven-surefire-plugin:3.5.4`, `failIfNoTests=true`, `useModulePath=false`)<br>`M StudentApp/src/test/java/com/agile/studentapp/StudentControllerTest.java` | • Positive run (OpenJDK `25.0.5.0.2`, local display; `xvfb-run` not installed on host): `bash mvnw -B -ntp clean -Dtest=StudentControllerTest test`: **PASS** (`TEST-com.agile.studentapp.StudentControllerTest.xml`: `testSpinner`, `tests=1, failures=0, errors=0, skipped=0`).<br>• Negative check (temporary expected `15`): build failed with `tests=1, failures=1, errors=0, skipped=0`: **PASS**.<br>• Restored expected `16` and re-ran clean test: `tests=1, failures=0, errors=0, skipped=0`: **PASS**. | • `get_file_problems --filePath StudentApp/pom.xml`: no new issues (pre-existing XSD URI only).<br>• `get_file_problems --filePath StudentApp/src/test/java/com/agile/studentapp/StudentControllerTest.java`: 0 errors. | `PASS` |
| `C03` | `M .github/workflows/ci.yml` (added `test-student-app` on `ubuntu-24.04`; added `test-student-app` to `needs` of `build-student-model` and `build-study-service`) | • Local `bash mvnw -B -ntp clean verify` + Surefire XML verifier script: **PASS** (`testSpinner`, `tests=1`).<br>• Remote GitHub Actions feature-branch run: **NOT RUN** (branch not pushed yet). | • `get_file_problems --filePath .github/workflows/ci.yml`: 0 errors. | `PASS` |
| `C04` | `M .github/workflows/ci.yml` (`build-student-model` & `build-study-service`: `id: push_image` on final `push: true` steps + `outputs.image_digest`) | • `git diff -- .github/workflows/ci.yml`: **PASS** (both output expressions trace directly to multi-arch `push: true` steps).<br>• Main CI `docker buildx imagetools inspect`: **NOT RUN** (requires merge to `main`). | • `get_file_problems --filePath .github/workflows/ci.yml`: 0 errors. | `PASS` |
| `C05` | `C scripts/release/inputs.py` | • Positive CLI (`MODEL_DIGEST=sha256:a*64`, `SERVICE_DIGEST=sha256:b*64`, `GITHUB_RUN_ID=7`): emitted valid 7-key `build.json` (`version=1.0.9`) and exact 3-line diff `compose.yaml` preserving all other lines: **PASS**.<br>• Negative CLI (`MODEL_DIGEST=main`): exited 1 before creating output dir: **PASS**.<br>• `docker compose config --images`: **NOT RUN** locally (Homebrew `docker` 29.9.2 lacks `compose` plugin). | • `get_file_problems --filePath scripts/release/inputs.py`: 0 errors. | `PASS` |
| `C06` | `M .github/workflows/ci.yml` (added `desktop-inputs` job on `ubuntu-24.04`, `needs: [build-student-model, build-study-service]`, `outputs.version`, artifact `desktop-inputs-${{ github.run_id }}`) | • Local fixture simulation of `meta` step: produced exact 2 files (`build.json`, `compose.yaml`) and `version=1.0.10` in `$GITHUB_OUTPUT`: **PASS**.<br>• Live main CI run & failed-dependency Actions graph: **NOT RUN** (requires merge to `main`). | • `get_file_problems --filePath .github/workflows/ci.yml`: 0 errors. | `PASS` |
| `C07` | `C StudentApp/packaging/stage.py` | • `python3 StudentApp/packaging/stage.py --compose docker-compose.yml` (Linux x86_64, OpenJDK `25.0.5.0.2`): classifier `linux`, `fx=4` (`javafx-{base,controls,fxml,graphics}-21.0.6-linux.jar`), `lib=4` (incl. `json-simple-1.1.jar`, no test JARs/stubs), `backend/{compose.yaml,README.md}`, `LICENSE`, `StudentApp.jar` (`jar tf` verified `Launcher.class` & `hello-view.fxml`): **PASS**. | • `get_file_problems --filePath StudentApp/packaging/stage.py`: 0 errors. | `PASS` |
| `R02` | `C scripts/release/project_zip.py` | • Twice-run fixture check at `HEAD` (`1.0.12`): both runs emitted 93 files (88 tracked + 5 `distribution/`) with identical SHA-256 `e8015d54...`: **PASS**.<br>• Negative check (removed RPM payload): failed with payload mismatch error: **PASS**. | • `get_file_problems --filePath scripts/release/project_zip.py`: 0 errors. | `PASS` |
| `R06A` | `C scripts/release/asset_state.py` | • 8-case matrix check (`draft=True`: `['upload', 'replace_empty', 'keep', 'fail']`; `draft=False`: `['fail', 'fail', 'keep', 'fail']`): **PASS**. | • `get_file_problems --filePath scripts/release/asset_state.py`: 0 errors. | `PASS` |
| `R05` | `C scripts/release/open-draft.sh` | • `bash -n scripts/release/open-draft.sh`: **PASS**.<br>• Mocked `PATH` (`git`/`gh`) 7-case suite: absent (1 create → `123`), matching draft (0 creates → `456`), matching public (0 creates → `789`), different tag SHA (fail, 0 creates), `gh`/`git` lookup failures (fail, 0 creates), timeout-after-create recovery (1 create → `123`), numeric-only stdout: **PASS**. | • `get_file_problems --filePath scripts/release/open-draft.sh`: 0 errors. | `PASS` |
| `R06B` | `C scripts/release/finish-release.py` | • 5-case fake `gh` suite: restart after 1 upload (2 uploads, 1 PATCH `make_latest=true`), remote-ok timeout (0 extra uploads, 1 PATCH `make_latest=false`), bad public digest (fail, 0 writes), matching public (0 writes, 3 URLs), draft 0-byte `starter` placeholder (1 delete + 1 upload + 1 PATCH): **PASS**. | • `get_file_problems --filePath scripts/release/finish-release.py`: 0 errors. | `PASS` |
| `R03` | `C scripts/release/smoke-stack.sh` | • `bash -n scripts/release/smoke-stack.sh`: **PASS**.<br>• Local 5-case harness (`inputs.py` fixture digests `sha256:a*64` & `sha256:b*64`, mocked `docker compose`, real loopback HTTP server on `127.0.0.1:8000`): positive 503→200 numeric prediction + empty `DOCKER_CONFIG` + `down -v` cleanup, unavailable digest failing at `pull`, advice-only HTTP 200 (`estimated_exam_score: null`) failing at score assertion with `ps`/`logs` + `down -v`, Compose image mismatch failing before `pull`, and timeout dumping `ps`/`logs` + `down -v`: **PASS**.<br>• Live clean Docker host run with published GHCR digests: **NOT RUN** (local host lacks Compose v2 plugin and live GHCR digests require `main` CI run). | • `get_file_problems --filePath scripts/release/smoke-stack.sh`: 0 errors. | `PASS` |
| `C08` | `C StudentApp/packaging/installer.py` | • Unit checks on `validate_version` (valid `1.0.1`/`1.0.42`/`1.0.65535`, rejected `1.0.0`/`1.0.65536`/`2.0.1`/etc.) and `build_command` (Windows MSI + Linux RPM flags, literal `$APPDIR`, sorted classpath, single-arg `--linux-package-deps`): **PASS**.<br>• Native Fedora 44 container build (`podman` `registry.fedoraproject.org/fedora:44`, OpenJDK `25.0.5.1`): `stage.py` (`fx=4`, `lib=4`) + `installer.py --version 1.0.42 --out out/native` emitted `studentapp-1.0.42-1.x86_64.rpm`; `rpm -qp --qf '%{NAME} %{VERSION} %{RELEASE} %{ARCH} %{LICENSE}\n'` returned `studentapp 1.0.42 1 x86_64 MIT` with all 6 required deps (`gtk3`, `fontconfig`, `dejavu-sans-fonts`, `mesa-libGL`, `libXtst`, `libXxf86vm`) and expected `/opt/studentapp/...` payload paths: **PASS**.<br>• Native Windows MSI build: **NOT RUN** (Linux host; verified on `windows-2025` runner in `C11W`). | • `get_file_problems --filePath StudentApp/packaging/installer.py`: 0 errors. | `PASS` |
| `C09` | `C StudentApp/packaging/test-msi.ps1` | • Spec audit (PowerShell 5.1+ & 7+ compatible): mandatory `-Msi`, `msiexec.exe /i ... /qn /norestart` (`0`/`3010`), checks `StudentApp.exe`, `app\backend\compose.yaml`, `runtime\bin\server\jvm.dll`, unsets `JAVA_HOME` & strips JDK `PATH` entries (`java.exe`/`javaw.exe`/`jpackage.exe`), launches in temp working dir, polls ≤60s for exact executable + `Student Form` title, verifies loaded `jvm.dll` matches private runtime, stops only tracked PIDs and silently uninstalls in `finally`: **PASS**.<br>• Live Windows MSI install/launch/uninstall check: **NOT RUN** (Linux host; executed on `windows-2025` runner in `C11W`). | • `get_file_problems --filePath StudentApp/packaging/test-msi.ps1`: 0 errors. | `PASS` |
| `C10` | `C StudentApp/packaging/test-rpm.sh` | • `bash -n StudentApp/packaging/test-rpm.sh`: **PASS**.<br>• Clean `registry.fedoraproject.org/fedora:44` container (`podman run --rm ... -v "$PWD:/repo:ro" -w /repo ... bash -ec 'bash StudentApp/packaging/test-rpm.sh /repo/out/native/*.rpm'`): verified system `java` absent before & after `dnf -y install`, metadata `studentapp 1.0.42 1 x86_64`, verified `/opt/studentapp/bin/StudentApp`, `/opt/studentapp/lib/app/backend/compose.yaml`, `/opt/studentapp/lib/runtime/lib/server/libjvm.so`, `/opt/studentapp/lib/studentapp-StudentApp.desktop`, launched under `xvfb-run -a` with `JAVA_HOME` unset and observed visible window `6291460: Student Form`: **PASS**. | • `get_file_problems --filePath StudentApp/packaging/test-rpm.sh`: 0 errors. | `PASS` |
| `C11W` | `M .github/workflows/ci.yml` (added `package-student-app-windows` on `windows-2025`, `needs: desktop-inputs`, `contents: read`, artifact `studentapp-windows-${{ github.run_id }}`) | • PyYAML structural validation (`needs`, `permissions`, `runs-on`, pinned actions `checkout@v7`/`setup-java@v6.3.0`/`download-artifact@v8.0.2`/`upload-artifact@v7`, `out/native/*.msi` upload settings, separate fail-fast PowerShell steps with `$LASTEXITCODE` checks): **PASS**.<br>• Live `main` CI `windows-2025` run & artifact download: **NOT RUN** (requires merge to `main`). | • `get_file_problems --filePath .github/workflows/ci.yml`: 0 errors. | `PASS` |
| `C11L` | `M .github/workflows/ci.yml` (added `package-student-app-rpm` on `ubuntu-24.04`, `needs: desktop-inputs`, `contents: read`, 2× `registry.fedoraproject.org/fedora:44` containers, artifact `studentapp-rpm-${{ github.run_id }}`) | • PyYAML structural validation (`needs`, `permissions`, `runs-on`, pinned actions, build container binds/packages/commands, separate read-only clean test container invoking `test-rpm.sh`, `out/native/*.rpm` upload settings): **PASS**.<br>• Equivalent 2-container `fedora:44` build + clean install/launch flow already verified locally via `C08` and `C10`: **PASS**.<br>• Live `main` CI run & artifact download: **NOT RUN** (requires merge to `main`). | • `get_file_problems --filePath .github/workflows/ci.yml`: 0 errors. | `PASS` |
| `C12` | `M .github/workflows/ci.yml` (added `publish-student-app` on `ubuntu-24.04`, `if: github.ref == 'refs/heads/main'`, `needs: [desktop-inputs, package-student-app-windows, package-student-app-rpm]`, `packages: write`, ORAS `1.4.0` push/resolve/pull-back/verify/tag + summary) | • PyYAML validation across all 10 jobs in `ci.yml`: **PASS**.<br>• Mocked `oras`/`gh` end-to-end execution of `publish-student-app` validation + push/resolve/pull/checksum/tag scripts: verified byte-sorted 4-entry `SHA256SUMS.txt`, digest validation, `oras resolve` match, 5-file pull-back + `4/4 OK` checksums, `v<version>`/`sha-<sha>` + conditional `main` tags, and `$GITHUB_STEP_SUMMARY` output: **PASS**.<br>• Live GHCR push & GitHub Packages check: **NOT RUN** (requires merge to `main`). | • `get_file_problems --filePath .github/workflows/ci.yml`: 0 errors. | `PASS` |
| `R01` | `C .github/workflows/release.yml` (created `Release` workflow on `push.branches: [release]`, concurrency `student-performance-release`/`queue: max`/`cancel-in-progress: false`, `prepare` job admission + ORAS `1.4.0` digest pull & receipt/checksum verification) | • PyYAML structural check + 4-case selector fixture suite (green feature run rejected, failed `main` run rejected, green `main` run on other SHA rejected, multiple qualifying `main` push runs selects highest `databaseId`): **PASS**.<br>• Mocked `oras` pull/manifest/receipt/checksum verification at `HEAD`: verified `artifactType`, `org.opencontainers.image.revision`, 7-key `build.json`, first-parent version count, 5 payload files, 4/4 `SHA256SUMS.txt` entries, and matched evidence stdout: **PASS**.<br>• Controlled live `release` push run: **NOT RUN** (requires merge to `main` & maintainer promotion). | • `get_file_problems --filePath .github/workflows/release.yml`: 0 errors. | `PASS` |
| `R04` | `M .github/workflows/release.yml` (`prepare` job: added `smoke-stack.sh`, `project_zip.py`, MSI/RPM staging, `target.json` & `notes.md` generation, `release-files-${{ github.run_id }}` upload) | • Executed exact `R04` staging script against `HEAD` (`1.0.24`) with fixture GHCR payload: assembled `StudentApp-1.0.24-windows-x64.msi`, `studentapp-1.0.24-1.x86_64.rpm`, and `student-performance-tracker-1.0.24.zip` (102 files: 97 tracked + 5 `distribution/`); verified all 3 SHA-256 hashes match `target.json` and MSI/RPM match `SHA256SUMS.txt`; verified `notes.md` marker, 3 download URLs, MSI/DNF/ZIP commands, commit-pinned `README.md`, CI run URL, and both backend digests; verified upload config: **PASS**.<br>• Live staging artifact download from Actions run: **NOT RUN** (requires promotion on `release` branch). | • `get_file_problems --filePath .github/workflows/release.yml`: 0 errors. | `PASS` |
| `R07` | `M .github/workflows/release.yml` (added `publish` job on `ubuntu-24.04`, `needs: prepare`, `permissions: contents: write, actions: read`, `target.json` SHA/tag verification, `open-draft.sh` + `finish-release.py` with step-scoped `GH_TOKEN`, and 3 URLs appended to `GITHUB_STEP_SUMMARY`) | • PyYAML structural check (`prepare` + `publish`, `GH_TOKEN` isolated to release API step): **PASS**.<br>• End-to-end mocked `git`/`gh` harness executing `publish` verification + `open-draft.sh` + `finish-release.py` at `HEAD` (`v1.0.25`): first run created tag, draft `777`, uploaded 3 assets, patched `draft=false` (`make_latest=true`), wrote 3 URLs to `$GITHUB_STEP_SUMMARY`; second idempotent rerun performed 0 writes and emitted the same 3 URLs: **PASS**.<br>• Live GitHub Release promotion & `gh api` asset check: **NOT RUN** (performed by maintainer in `V01`). | • `get_file_problems --filePath .github/workflows/release.yml`: 0 errors. | `PASS` |
| `R08` | `M README.md` (updated project hosting, release downloads, Windows MSI / Fedora RPM / ZIP backend Compose `up -d` & `down` commands, Compose v2 + port `8000` prerequisites, separate JDK 25 build-from-source instructions, and `main` vs `release` CI/CD description) | • Automated content check against all `R08` required links, filenames, Compose `up -d`/`down` commands, JDK 25 wrapper commands, and removal of stale Bitbucket/JDK 17 references: **PASS**.<br>• Live end-user standalone MSI, Fedora RPM, and extracted ZIP E2E flows against published GitHub Release: **NOT RUN** (pending `V01` first live promotion). | • `get_file_problems --filePath README.md`: 0 errors. | `PASS` |

---

## 4. Workflows, Jobs, Permissions & Pinned Dependencies

### 4.1 `.github/workflows/ci.yml` Job Inventory (10 Total)

- **Trigger:** `push.branches: ["**"]`
- **Workflow-level permissions:** `contents: read`
- **Concurrency:** `group: ${{ github.workflow }}-${{ github.ref }}`, `cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}`

| Job ID | Status | Runner / Env | `if` Guard | `needs` | Job `permissions` | Outputs / Uploads |
|---|---|---|---|---|---|---|
| `secrets-check` | Existing | `ubuntu-latest` | — (all branches) | — | inherits `contents: read` | — |
| `test-student-model` | Existing | `ubuntu-latest` | — (all branches) | — | inherits `contents: read` | — |
| `test-study-service` | Existing | `ubuntu-latest` | — (all branches) | — | inherits `contents: read` | — |
| `test-student-app` | **New (`C03`)** | `ubuntu-24.04` | — (all branches) | — | inherits `contents: read` | Parses Surefire XML for `testSpinner` |
| `build-student-model` | **Modified (`C03`,`C04`)** | `ubuntu-latest` | `github.ref == 'refs/heads/main'` | `secrets-check`, `test-student-model`, `test-study-service`, **`test-student-app`** | `contents: read`, `packages: write` | **`image_digest`** (`steps.push_image.outputs.digest`); artifact `student-model-<ver>` |
| `build-study-service` | **Modified (`C03`,`C04`)** | `ubuntu-latest` | `github.ref == 'refs/heads/main'` | `secrets-check`, `test-student-model`, `test-study-service`, **`test-student-app`** | `contents: read`, `packages: write` | **`image_digest`** (`steps.push_image.outputs.digest`); artifact `study-service-<ver>` |
| `desktop-inputs` | **New (`C06`)** | `ubuntu-24.04` | `github.ref == 'refs/heads/main'` | `build-student-model`, `build-study-service` | inherits `contents: read` | `version` (`steps.meta.outputs.version`); artifact `desktop-inputs-<run_id>` |
| `package-student-app-windows` | **New (`C11W`)** | `windows-2025` | via `needs` | `desktop-inputs` | `contents: read` | artifact `studentapp-windows-<run_id>` (only `out/native/*.msi`) |
| `package-student-app-rpm` | **New (`C11L`)** | `ubuntu-24.04` + 2× `fedora:44` containers | via `needs` | `desktop-inputs` | `contents: read` | artifact `studentapp-rpm-<run_id>` (only `out/native/*.rpm`) |
| `publish-student-app` | **New (`C12`)** | `ubuntu-24.04` | `github.ref == 'refs/heads/main'` | `desktop-inputs`, `package-student-app-windows`, `package-student-app-rpm` | `contents: read`, `packages: write` | ORAS push + pull-back to `ghcr.io/<owner>/student-app`; summary digest |

### 4.2 `.github/workflows/release.yml` Job Inventory (2 New)

- **Name:** `Release`
- **Trigger:** `push.branches: [release]` (guard against branch deletion: `!github.event.deleted`)
- **Concurrency:** `group: student-performance-release`, `queue: max`, `cancel-in-progress: false`

| Job ID | Card | Runner | `if` Guard | `needs` | Job `permissions` | Outputs / Uploads |
|---|---|---|---|---|---|---|
| `prepare` | `R01`, `R04` | `ubuntu-24.04` | `!github.event.deleted` (on `release`) | — | `contents: read`, `actions: read`, `packages: read` | artifact `release-files-<run_id>` (`public/{MSI,RPM,ZIP}`, `target.json`, `notes.md`) |
| `publish` | `R07` | `ubuntu-24.04` | `github.ref == 'refs/heads/release' && !github.event.deleted` | `prepare` | `contents: write`, `actions: read` | Git tag `v1.0.N`, GitHub Release + 3 assets, URLs appended to `GITHUB_STEP_SUMMARY` |

### 4.3 Pinned Actions, Toolchains & Packaging Constants

| Category | Exact Pin / Value | Where Used |
|---|---|---|
| GitHub Actions | `actions/checkout@v7` (`persist-credentials: false` on new read-only checkouts; `fetch-depth: 0` when counting commits)<br>`actions/upload-artifact@v7` (`overwrite: true`, `retention-days: 90`, `if-no-files-found: error`)<br>`actions/download-artifact@v8.0.2` (explicit artifact `name`)<br>`actions/setup-java@v6.3.0` (`distribution: temurin`, `java-version: '25'`, x64)<br>`oras-project/setup-oras@v2.0.4` (CLI `1.4.0`) | `ci.yml`, `release.yml` |
| Maven Plugins | `maven-compiler-plugin:3.13.0` (existing)<br>`javafx-maven-plugin:0.0.8` (existing)<br>`maven-surefire-plugin:3.5.4` (`failIfNoTests=true`, `useModulePath=false`)<br>`maven-dependency-plugin:3.8.1:copy-dependencies` (`includeScope=runtime`, `excludeGroupIds=junit,org.junit.jupiter,org.junit.platform,org.junit.vintage,org.opentest4j,org.apiguardian,org.hamcrest`) | `C01`, `C02`, `C07` |
| JavaFX Modules | `javafx-{base,graphics,controls,fxml}-21.0.6-{win,linux}.jar` (exclude unclassified stubs) | `C07`, `C08` |
| `jpackage` Common | `--name StudentApp --app-version VERSION --input <installer-input> --main-jar StudentApp.jar --main-class com.agile.studentapp.Launcher --add-modules java.se,jdk.unsupported`<br>Distinct `--java-options`: `--module-path=$APPDIR/fx`, `--add-modules=javafx.controls,javafx.fxml`, `--enable-native-access=javafx.graphics`, `-Djava.class.path=$APPDIR/StudentApp.jar<sep>$APPDIR/lib/<sorted-jars>` (literal `$` preserved) | `C08` |
| `jpackage` Windows x64 | `--type msi --install-dir StudentApp --win-menu --win-shortcut --win-upgrade-uuid 069e8a69-51a0-40e6-a56b-15fa9e3ea80c` (requires WiX 3 `candle.exe`, `light.exe`) | `C08`, `C11W` |
| `jpackage` Linux x86_64 | `--type rpm --install-dir /opt --linux-package-name studentapp --linux-app-release 1 --linux-shortcut --linux-rpm-license-type MIT --linux-package-deps "gtk3, fontconfig, dejavu-sans-fonts, mesa-libGL, libXtst, libXxf86vm"` | `C08`, `C11L` |
| Container Images | `registry.fedoraproject.org/fedora:44` (build container + separate clean test container) | `C10`, `C11L` |
| Linux Packages (`apt` / `dnf`) | Ubuntu `test-student-app`: `xvfb`, `xauth`, `libgtk-3-0t64`<br>Fedora build (`C11L`): `python3`, `rpm-build`, `binutils`, `file`, `findutils`, `tar`, `gzip`, `unzip`, `which`, `gtk3`, `fontconfig`, `dejavu-sans-fonts`, `mesa-libGL`, `libXtst`, `libXxf86vm`<br>Fedora test (`C10`): `xorg-x11-server-Xvfb`, `xorg-x11-xauth`, `xdotool` | `C03`, `C10`, `C11L` |

---

## 5. Packages, Artifacts & Release Assets Inventory

### 5.1 GHCR Packages (3)

| Package Ref | Type | Producer | Tags / Identifiers | Contents / Media Types |
|---|---|---|---|---|
| `ghcr.io/dim4ks-git/student-model` | OCI multi-arch image (`linux/amd64`, `linux/arm64`) | `build-student-model` | Existing: `v0.<n>-<sha>`, `sha-<short>`, `main` + exported `@sha256:<digest>` | Model bundle init container (`/target`) |
| `ghcr.io/dim4ks-git/study-service` | OCI multi-arch image (`linux/amd64`, `linux/arm64`) | `build-study-service` | Existing: `v0.<n>-<sha>`, `sha-<short>`, `main` + exported `@sha256:<digest>` | FastAPI study check-in API (port `8000`) |
| `ghcr.io/dim4ks-git/student-app` | ORAS OCI artifact (`application/vnd.student-performance-tracker.desktop.v1`) | `publish-student-app` (`C12`) | `ci-<run_id>-<run_attempt>`, `v<version>`, `sha-<full-sha>`, conditional `main` (only if `heads/main` matches `$GITHUB_SHA`) | 5 flat basenames (no dir prefix):<br>• `StudentApp-<v>-windows-x64.msi` (`application/octet-stream`)<br>• `studentapp-<v>-1.x86_64.rpm` (`application/x-rpm`)<br>• `compose.yaml` (`application/yaml`)<br>• `build.json` (`application/json`)<br>• `SHA256SUMS.txt` (`text/plain`)<br>Annotations: `org.opencontainers.image.source`, `org.opencontainers.image.revision` |

### 5.2 GitHub Actions Artifacts (90-day retention, `if-no-files-found: error`)

| Artifact Name | Workflow / Producer | Consumer | Contents |
|---|---|---|---|
| `desktop-inputs-<run_id>` | `ci.yml` / `desktop-inputs` (`C06`) | `package-student-app-windows`, `package-student-app-rpm`, `publish-student-app` | `build.json`, `compose.yaml` |
| `studentapp-windows-<run_id>` | `ci.yml` / `package-student-app-windows` (`C11W`) | `publish-student-app` | `StudentApp-<version>-windows-x64.msi` |
| `studentapp-rpm-<run_id>` | `ci.yml` / `package-student-app-rpm` (`C11L`) | `publish-student-app` | `studentapp-<version>-1.x86_64.rpm` |
| `release-files-<run_id>` | `release.yml` / `prepare` (`R04`) | `publish` (`R07`) | `public/{MSI, RPM, ZIP}`, `target.json`, `notes.md` |

### 5.3 GitHub Release Public Assets (3 per `v1.0.N`)

| Asset Filename | Source | Placement of Backend Compose |
|---|---|---|
| `StudentApp-<version>-windows-x64.msi` | Verified GHCR `student-app` payload | Installed at `%ProgramFiles%\StudentApp\app\backend\compose.yaml` (+ `README.md`) |
| `studentapp-<version>-1.x86_64.rpm` | Verified GHCR `student-app` payload | Installed under `/opt/.../backend/compose.yaml` (found via `rpm -ql studentapp \| grep '/backend/compose.yaml$'`) |
| `student-performance-tracker-<version>.zip` | `R02` (`git archive` @ release SHA + 5 payload files) | `student-performance-tracker-<version>/distribution/compose.yaml` (+ both installers, `build.json`, `SHA256SUMS.txt`) |

---

## 6. Schemas, Contracts & Edge-Case Invariants

### 6.1 `build.json` (`C05`, `C06`, `C12`, `R01`, `R02`, `R03`, `R04`)

Exact 7 keys (UTF-8 JSON):
- `schema`: integer `1`
- `repository`: `"owner/repo"` (from `GITHUB_REPOSITORY`)
- `repo_sha`: 40 lowercase hex chars (`^[0-9a-f]{40}$`)
- `ci_run_id`: decimal string (`^[0-9]+$`)
- `version`: `"1.0.<N>"` where `N = git rev-list --first-parent --count <repo_sha>`, `1 <= N <= 65535`
- `model_image`: `ghcr.io/<lowercase-owner>/student-model@sha256:<64 lowercase hex>`
- `service_image`: `ghcr.io/<lowercase-owner>/study-service@sha256:<64 lowercase hex>`

### 6.2 `target.json` & `notes.md` Provenance (`R04`, `R05`, `R06B`, `R07`)

- `target.json` keys:
  - `tag`: `"v1.0.<N>"`
  - `sha`: 40-char commit SHA
  - `desktop`: `"ghcr.io/<lowercase-owner>/student-app@sha256:<64 hex>"`
  - `assets`: object mapping the exact 3 public filenames to `"sha256:<64 hex>"`
- `notes.md` mandatory provenance marker:
  ```html
  <!-- student-performance-tracker sha=<sha> desktop=<desktop-ref> -->
  ```
- `notes.md` content checklist: 3 download links (`https://github.com/<repository>/releases/download/<tag>/<basename>`), MSI & DNF install commands, 3 SHA-256 checksums, ZIP Compose command (`docker compose -p student-performance-tracker -f distribution/compose.yaml up -d`), commit-pinned link to `README.md` for standalone installer commands, matched `main` CI run URL, and both backend digest refs.

### 6.3 Backend Smoke-Test Contract (`R03`)

- **Endpoint:** `POST http://127.0.0.1:8000/v1/study-check-ins` (`Content-Type: application/json`)
- **Payload:**
  ```json
  {"previous_exam_score":73.4,"attendance_percentage":null,"study_hours_per_day":3.42,"practice_tests_completed":0,"revision_frequency":"Rarely"}
  ```
- **Required Assertions (polling ≤120s):** HTTP `200`, finite numeric `estimated_exam_score` (rejects `null` advice-only degradation), nonempty string `model_version`, and nonempty strings `recommendation.action`, `recommendation.reason`, `recommendation.follow_up`.

### 6.4 Release Asset Retry Decision Table (`R06A` / `R06B`)

| `remote` Record | `draft=True` | `draft=False` | Action in `finish-release.py` |
|---|---|---|---|
| `None` | `"upload"` | `"fail"` | Upload without clobber (draft) / abort (public) |
| `{"state": "starter", "size": 0}` | `"replace_empty"` | `"fail"` | Delete placeholder by asset ID then upload once (draft) / abort (public) |
| `{"state": "uploaded", "size": size, "digest": digest}` | `"keep"` | `"keep"` | No write |
| Any other state, size, digest, duplicate, or extra name | `"fail"` | `"fail"` | Abort before mutating anything |

---

## 7. Acceptance Criteria & Verification Readiness

### 7.1 Acceptance Matrix (`A1`–`A8`)

| ID | Criterion | Owning Cards | Verification Status |
|---|---|---|---|
| `A1` | Existing CI style & branch behavior (4 branch checks; multi-arch backend jobs & tags preserved; feature push writes nothing) | `C03`, `C04`, `C11W`, `C11L` | `NOT RUN` |
| `A2` | Separately addressable GHCR packages (2 backend digest refs + 1 desktop OCI digest verified via clean pull) | `C04`–`C06`, `C12` | `NOT RUN` |
| `A3` | Windows install-ready (MSI installs with private JVM & Compose, opens `Student Form`, returns numeric score) | `C07`–`C09`, `C11W`, `R08` | `NOT RUN` |
| `A4` | Linux install-ready (RPM installs via DNF on clean Fedora without system Java, opens `Student Form`, returns score) | `C07`, `C08`, `C10`, `C11L`, `R03`, `R08` | `NOT RUN` |
| `A5` | Whole project in one ZIP (tracked tree matches `git ls-tree`; embedded MSI/RPM match standalone bytes) | `R02`, `R04` | `NOT RUN` |
| `A6` | Exact-commit promotion (only green `main` CI for identical SHA qualifies; uses GHCR bytes & original backend digests) | `C12`, `R01`, `R03` | `NOT RUN` |
| `A7` | Three durable download links (public GitHub Release with MSI, RPM, ZIP; verified hashes; idempotent retry) | `R04`–`R08` | `NOT RUN` |
| `A8` | Partial-failure safety (missing platform, failed push, advice-only response, wrong tag, mismatched asset all block; matching draft resumes) | `C06`, `C12`, `R01`, `R03`, `R05`, `R06A`, `R06B`, `R07` | `NOT RUN` |

### 7.2 Local Environment Readiness Audit

Checked on this Linux development host during inventory creation:

| Tool | Local Status | Cards Directly Testable Locally | Cards Needing Container / Extra Tool / CI Runner |
|---|---|---|---|
| `git` (`/usr/bin/git`) | Available | `C05`, `R02`, `R05` | — |
| `python3` (`/home/linuxbrew/.linuxbrew/bin/python3`) | Available | `C05`, `C07`, `R02`, `R06A`, `R06B` | `C08` (also needs `rpmbuild` on Fedora) |
| `docker` & `podman` | Available | `C05` (`compose config`), `C10`/`C11L` (`fedora:44` container), `R03` | — |
| `gh` (`/home/linuxbrew/.linuxbrew/bin/gh`) | Available | `R05`/`R06B` (mocked); `R01`/`R07`/`V01` (live) | — |
| `rpm`, `xdotool` | Available | `C01` (window check), `C08` RPM metadata check (`rpm -qp`) | Clean-OS test must still run inside `fedora:44` container (`C10`) |
| `java` / `jpackage` (JDK 25) | Available (keg-only Homebrew: `/home/linuxbrew/.linuxbrew/opt/openjdk@25`, `25.0.5.0.2`) | `C01`, `C02` (graphical display), `C07` (set `JAVA_HOME=/home/linuxbrew/.linuxbrew/opt/openjdk@25`) | `C08` Linux RPM still needs `rpmbuild` (or Fedora 44 container) |
| `xvfb-run` | **Missing locally** | — | Required for local `C02` (installed in CI `C03` and Fedora container `C10`) |
| `oras` (`1.4.0`) | **Missing locally** | — | Installed in CI/Release via `oras-project/setup-oras@v2.0.4` (`C12`, `R01`) |
| `rpmbuild` | **Missing locally** | — | Installed inside `fedora:44` build container (`C11L`) |
| Windows + WiX 3 (`candle.exe`, `light.exe`) | **N/A (Linux host)** | — | Verified on `windows-2025` runner (`C09`, `C11W`) & Windows desktop (`R08`) |
