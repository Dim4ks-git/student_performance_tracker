# Student Performance Tracker

The Student Performance Tracker is a JavaFX desktop application designed to help students understand their academic performance and identify practical ways to improve. It collects student-reported data, analyses performance trends, and provides personalised suggestions to support academic growth.

## Project Stack
- GitHub (`Dim4ks-git/student_performance_tracker`) for source control, GitHub Actions CI/CD, GitHub Container Registry (GHCR), and GitHub Releases
- JavaFX (bundled with a private JDK 25 runtime in native installers) for the desktop graphical user interface
- FastAPI (`study_service`) and scikit-learn (`student_model`) packaged as Docker Compose v2 containers for local score predictions and study recommendations

## Installation

Download the latest release from GitHub Releases:
https://github.com/Dim4ks-git/student_performance_tracker/releases/latest

Each release provides three downloads (Java and Maven are **not** required to run the packaged installers):
- **Windows x64 installer (`StudentApp-<version>-windows-x64.msi`)**: Installs the desktop app with its bundled Java runtime, JavaFX, Start Menu entry, and matching backend Compose file.
- **Fedora Linux x86_64 package (`studentapp-<version>-1.x86_64.rpm`)**: Installs the desktop app with its bundled Java runtime, JavaFX, application menu entry, and matching backend Compose file.
- **Whole-project archive (`student-performance-tracker-<version>.zip`)**: Contains the full repository at the release commit plus a `distribution/` folder with both installers, the pinned `compose.yaml`, build metadata, and checksums.

### Backend Prerequisites (for Score Predictions and Recommendations)
- **Docker with Compose v2** (Docker Desktop in Linux-container mode on Windows, or Docker Engine with the Compose v2 plugin on Linux)
- **Free host port `8000`** on `127.0.0.1` (`localhost`)

The first `docker compose ... up -d` pulls two pinned images from GHCR (`student-model` and `study-service`). The `student-model` one-shot container installs the model bundle into the shared volume and normally exits successfully (`0`) while `study-service` stays running on port `8000`.

### Windows x64 (Standalone MSI)
1. Double-click `StudentApp-<version>-windows-x64.msi` to install, then open **StudentApp** from the Start Menu.
2. Start the matching local backend in PowerShell:
   ```powershell
   docker compose -p student-performance-tracker -f "$env:ProgramFiles\StudentApp\app\backend\compose.yaml" up -d
   ```
3. Stop the backend when finished:
   ```powershell
   docker compose -p student-performance-tracker -f "$env:ProgramFiles\StudentApp\app\backend\compose.yaml" down
   ```

### Fedora Linux x86_64 (Standalone RPM)
1. Install the package and open **StudentApp** from your application menu:
   ```bash
   sudo dnf install ./studentapp-<version>-1.x86_64.rpm
   ```
2. Start the matching local backend:
   ```bash
   compose_file=$(rpm -ql studentapp | grep '/backend/compose.yaml$')
   docker compose -p student-performance-tracker -f "$compose_file" up -d
   ```
3. Stop the backend when finished:
   ```bash
   compose_file=$(rpm -ql studentapp | grep '/backend/compose.yaml$')
   docker compose -p student-performance-tracker -f "$compose_file" down
   ```

### Whole-Project Archive (ZIP)
1. Extract `student-performance-tracker-<version>.zip` and install the MSI or RPM from `distribution/` (or run from source below).
2. From the extracted project root, start the matching local backend:
   ```bash
   docker compose -p student-performance-tracker -f distribution/compose.yaml up -d
   ```
3. Stop the backend when finished:
   ```bash
   docker compose -p student-performance-tracker -f distribution/compose.yaml down
   ```

## Build from Source (Developers)

### Prerequisites
- **JDK 25** (the bundled Maven wrapper manages Maven automatically)
- Git

### Clone and Run
```bash
git clone https://github.com/Dim4ks-git/student_performance_tracker.git
cd student_performance_tracker/StudentApp
```

- **Linux:**
  ```bash
  bash mvnw javafx:run
  ```
- **Windows (PowerShell):**
  ```powershell
  .\mvnw.cmd javafx:run
  ```

## CI/CD and Releases
GitHub Actions automates validation, packaging, and release promotion across two branches:
- **`main` (CI & GHCR):** Every pushed branch runs secret scanning, Python unit tests (`student_model`, `study_service`), and JavaFX tests (`StudentApp`). Pushes to `main` publish multi-arch `student-model` and `study-service` container images to GHCR, build and install-test both the Windows MSI and Fedora RPM against those pinned image digests, and publish the verified desktop OCI artifact (`student-app`) to GHCR.
- **`release` (Tested-Commit Promotion):** A maintainer fast-forwards `release` to a commit with a completed green `main` CI run. The Release workflow pulls that exact commit's verified GHCR desktop artifact by digest, smoke-tests the pinned backend stack for a real numeric prediction, assembles the deterministic whole-project ZIP, and publishes the versioned GitHub Release (`v1.0.N`) with the MSI, RPM, and ZIP downloads.

## Features
- Track academic performance indicators
- Analyse trends over time
- Receive personalised improvement recommendations
- Use a desktop interface built with JavaFX
