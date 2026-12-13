
name: Containerized Application CI

on:
  push:
    branches:
      - main
    tags:
      - "v*"
  pull_request:
    branches:
      - main
  workflow_dispatch:

permissions:
  contents: read
  packages: write

concurrency:
  group: ci-${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

jobs:
  security-and-test:
    name: Test, Security Scan and Publish
    runs-on: ubuntu-24.04
    timeout-minutes: 30

    steps:
      - name: Checkout Repository
        uses: actions/checkout@v7

      - name: Set up Python
        uses: actions/setup-python@v7
        with:
          python-version: "3.12"
          cache: pip
          cache-dependency-path: |
            requirements.txt
            requirements-dev.txt

      - name: Install Dependencies
        run: |
          python -m pip install --upgrade pip
          python -m pip install -r requirements-dev.txt

      - name: Pull Integration Test Images
        run: |
          docker pull postgres:17-alpine
          docker pull redis:7.4-alpine
          docker image inspect postgres:17-alpine redis:7.4-alpine

      - name: Validate Python Syntax
        run: python -m compileall -q app migrations tests

      - name: Run Integration Tests
        run: make validate

      - name: Build Application Image
        id: build_image
        run: |
          docker build \
            --label "org.opencontainers.image.source=https://github.com/${GITHUB_REPOSITORY}" \
            --label "org.opencontainers.image.revision=${GITHUB_SHA}" \
            --label "org.opencontainers.image.description=Containerized Task Management Platform" \
            -t task-platform-api:ci-${GITHUB_SHA} \
            -f Dockerfile .

      # Diagnostic: identify every setuptools installation
      # inside the final image, including alternate Python paths.

      - name: Inspect Python and Setuptools in Image
        if: ${{ always() && steps.build_image.outcome == 'success' }}
        env:
          IMAGE: task-platform-api:ci-${{ github.sha }}
        run: |
          docker run --rm \
            --user 0:0 \
            --entrypoint sh \
            "$IMAGE" -ec '
              echo "=== Python interpreters ==="

              for py in \
                /usr/local/bin/python \
                /opt/venv/bin/python \
                /usr/bin/python3; do

                if [ -x "$py" ]; then
                  echo "--- $py"
                  "$py" --version
                  "$py" -m pip show setuptools || true
                fi
              done

              echo ""
              echo "=== All Setuptools Metadata Locations ==="

              find /usr/local/lib /usr/lib /opt/venv/lib \
                -type f \
                \( -path "*/setuptools-*.dist-info/METADATA" \
                -o -path "*/setuptools.egg-info/PKG-INFO" \) \
                -print 2>/dev/null |
              while IFS= read -r metadata; do
                echo "--- $metadata"
                grep -m1 "^Version:" "$metadata" || true
              done
            '

      - name: Trivy Filesystem Security Scan
        uses: aquasecurity/trivy-action@v0.36.0
        with:
          scan-type: fs
          scan-ref: .
          scanners: vuln,misconfig,secret
          vuln-type: os,library
          severity: CRITICAL,HIGH
          ignore-unfixed: true
          format: table
          output: trivy-fs-report.txt
          exit-code: "1"

      - name: Trivy Container Image Scan
        if: ${{ always() && steps.build_image.outcome == 'success' }}
        uses: aquasecurity/trivy-action@v0.36.0
        with:
          scan-type: image
          image-ref: task-platform-api:ci-${{ github.sha }}
          scanners: vuln
          vuln-type: os,library
          severity: CRITICAL,HIGH
          ignore-unfixed: true
          format: table
          output: trivy-image-report.txt
          exit-code: "1"

      # JSON report gives us detailed package paths.

      - name: Generate Detailed Trivy JSON Report
        if: ${{ always() && steps.build_image.outcome == 'success' }}
        uses: aquasecurity/trivy-action@v0.36.0
        with:
          scan-type: image
          image-ref: task-platform-api:ci-${{ github.sha }}
          scanners: vuln
          vuln-type: os,library
          severity: CRITICAL,HIGH
          ignore-unfixed: true
          format: json
          output: trivy-image-report.json
          exit-code: "0"

      - name: Generate Image SBOM
        if: ${{ always() && steps.build_image.outcome == 'success' }}
        uses: aquasecurity/trivy-action@v0.36.0
        with:
          scan-type: image
          image-ref: task-platform-api:ci-${{ github.sha }}
          format: cyclonedx
          output: sbom.cdx.json
          exit-code: "0"

      - name: Upload Security Reports and SBOM
        if: always()
        uses: actions/upload-artifact@v7
        with:
          name: security-reports-${{ github.run_id }}
          path: |
            trivy-fs-report.txt
            trivy-image-report.txt
            trivy-image-report.json
            sbom.cdx.json
          if-no-files-found: warn
          retention-days: 30

      - name: Set Lowercase Image Name
        id: image_name
        if: >-
          github.event_name != 'pull_request' &&
          (github.ref == 'refs/heads/main' ||
           startsWith(github.ref, 'refs/tags/v'))
        shell: bash
        run: |
          IMAGE_NAME="ghcr.io/${GITHUB_REPOSITORY,,}"
          echo "image=${IMAGE_NAME}" >> "$GITHUB_OUTPUT"

      - name: Generate Docker Metadata
        id: meta
        if: >-
          github.event_name != 'pull_request' &&
          (github.ref == 'refs/heads/main' ||
           startsWith(github.ref, 'refs/tags/v'))
        uses: docker/metadata-action@v6.2.0
        with:
          images: ${{ steps.image_name.outputs.image }}
          tags: |
            type=ref,event=branch
            type=ref,event=tag
            type=sha,format=long,prefix=sha-
            type=raw,value=latest,enable={{is_default_branch}}

      - name: Login to GitHub Container Registry
        if: >-
          github.event_name != 'pull_request' &&
          (github.ref == 'refs/heads/main' ||
           startsWith(github.ref, 'refs/tags/v'))
        uses: docker/login-action@v4.8.0
        with:
          registry: ghcr.io
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}

      - name: Push Verified Image to GHCR
        if: >-
          github.event_name != 'pull_request' &&
          (github.ref == 'refs/heads/main' ||
           startsWith(github.ref, 'refs/tags/v'))
        env:
          LOCAL_IMAGE: task-platform-api:ci-${{ github.sha }}
          IMAGE_TAGS: ${{ steps.meta.outputs.tags }}
        shell: bash
        run: |
          while IFS= read -r tag; do
            [ -n "$tag" ] || continue
            echo "Publishing: $tag"
            docker tag "$LOCAL_IMAGE" "$tag"
            docker push "$tag"
          done <<< "$IMAGE_TAGS"

      - name: Cleanup Test Containers
        if: always()
        run: make test-stack-down
